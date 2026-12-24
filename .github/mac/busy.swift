// Keeps the graphics chip busy in bursts, so a test can see what the game does on a slow or busy Mac.  swift busy.swift <seconds of each burst> <seconds of pause>
import Foundation
import Metal
let want = Double(CommandLine.arguments[1])!, pause = Double(CommandLine.arguments[2])!
let dev = MTLCreateSystemDefaultDevice()!
var q = dev.makeCommandQueue()!, bad = 0
let src = """
#include <metal_stdlib>
using namespace metal;
kernel void burn(device float *o [[buffer(0)]], constant uint &n [[buffer(1)]], uint i [[thread_position_in_grid]]) {
  float x = float(i) * 0.001; for (uint k = 0; k < n; k++) { x = fract(sin(x) * 43758.5 + 0.1); } o[i] = x; }
"""
let p = try! dev.makeComputePipelineState(function: dev.makeLibrary(source: src, options: nil).makeFunction(name: "burn")!)
let count = 1 << 18, out = dev.makeBuffer(length: count * 4, options: .storageModePrivate)!
var n: UInt32 = 200
while true {
  let c = q.makeCommandBuffer()!, e = c.makeComputeCommandEncoder()!
  e.setComputePipelineState(p); e.setBuffer(out, offset: 0, index: 0); e.setBytes(&n, length: 4, index: 1)
  e.dispatchThreads(MTLSize(width: count, height: 1, depth: 1), threadsPerThreadgroup: MTLSize(width: p.maxTotalThreadsPerThreadgroup, height: 1, depth: 1))
  e.endEncoding(); let t = Date(); c.commit(); c.waitUntilCompleted()
  let took = Date().timeIntervalSince(t)
  print(String(format: "%.0f burst %.2f s n=%d %@", Date().timeIntervalSince1970, took, n, c.error == nil ? "" : "\(c.error!)")); fflush(stdout)
  if c.error != nil {                      // macOS cut a burst off: rest, start gently again, give up after 20 times
    bad += 1; if bad > 20 { exit(1) }
    q = dev.makeCommandQueue()!; n = 20000; Thread.sleep(forTimeInterval: 3); continue
  }
  n = UInt32(min(6.0e5, max(100, Double(n) * min(4, max(0.3, want / max(0.001, took))))))
  if took > want * 0.5 { Thread.sleep(forTimeInterval: pause) }
}
