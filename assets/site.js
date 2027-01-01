/* Vowkeepers landing: progressive enhancement only. No third-party calls except the notify endpoint and feedback form action you configure. */
(function () {
  "use strict";

  // Open the FAQ item targeted by the hash (e.g. the footer AI disclosure link).
  function openHash() {
    var id = decodeURIComponent(location.hash.slice(1));
    var el = id && document.getElementById(id);
    if (el && el.tagName === "DETAILS") { el.open = true; }
  }
  window.addEventListener("hashchange", openHash);
  openHash();


  var rtl = document.documentElement.dir === "rtl";

  // Language switch keeps your place: send the section you are reading as the hash.
  var sw = document.querySelector("[data-lang-switch]");
  if (sw) {
    var base = sw.getAttribute("href");
    sw.addEventListener("click", function () {
      var cur = "";
      var secs = document.querySelectorAll("main section[id]");
      for (var i = 0; i < secs.length; i++) {
        if (secs[i].getBoundingClientRect().top <= 140) { cur = secs[i].id; }
      }
      if (cur === "top") { cur = ""; }
      sw.setAttribute("href", base + (cur ? "#" + cur : ""));
    });
  }

  // Sticky mobile CTA: hide it while the hero button or the pricing buttons are on screen.
  var sticky = document.querySelector(".sticky-cta");
  if (sticky && "IntersectionObserver" in window) {
    var seen = {};
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { seen[e.target.id || e.target.className] = e.isIntersecting; });
      var any = Object.keys(seen).some(function (k) { return seen[k]; });
      sticky.classList.toggle("is-hidden", any);
    });
    var t1 = document.querySelector(".hero .cta-row .btn-primary");
    var t2 = document.getElementById("pricing");
    var t3 = document.getElementById("closing");
    [t1, t2, t3].forEach(function (el) { if (el) { io.observe(el); } });
  }

  // Lightbox: keyboard (Esc, arrows; arrows flip in RTL), touch swipe, focus restore.
  var dlg = document.getElementById("lightbox");
  var shots = Array.prototype.slice.call(document.querySelectorAll("a.shot"));
  if (dlg && shots.length && typeof dlg.showModal === "function") {
    var img = dlg.querySelector("img");
    var cap = dlg.querySelector("figcaption");
    var count = dlg.querySelector(".lb-count");
    var idx = 0, opener = null;
    var show = function (i) {
      idx = (i + shots.length) % shots.length;
      var a = shots[idx];
      img.width = +a.dataset.w; img.height = +a.dataset.h;
      img.src = a.getAttribute("href");
      img.alt = a.dataset.alt;
      cap.textContent = a.dataset.alt;
      count.textContent = dlg.dataset.count.replace("{n}", idx + 1).replace("{total}", shots.length);
    };
    var open = function (i, from) {
      opener = from; show(i);
      dlg.showModal(); document.body.classList.add("lb-open");
      dlg.querySelector("[data-lb=close]").focus();
    };
    shots.forEach(function (a, i) {
      a.addEventListener("click", function (e) { e.preventDefault(); open(i, a); });
    });
    var step = function (d) { show(idx + d); };
    dlg.addEventListener("click", function (e) {
      var b = e.target.closest("[data-lb]");
      if (b) {
        var k = b.dataset.lb;
        if (k === "close") { dlg.close(); } else { step(k === "next" ? 1 : -1); }
      } else if (e.target === dlg || e.target.classList.contains("lb-stage")) { dlg.close(); }
    });
    dlg.addEventListener("keydown", function (e) {
      if (e.key === "ArrowRight") { step(rtl ? -1 : 1); e.preventDefault(); }
      else if (e.key === "ArrowLeft") { step(rtl ? 1 : -1); e.preventDefault(); }
    });
    dlg.addEventListener("close", function () {
      document.body.classList.remove("lb-open");
      if (opener) { opener.focus(); }
    });
    var x0 = null;
    dlg.addEventListener("touchstart", function (e) { x0 = e.changedTouches[0].clientX; }, { passive: true });
    dlg.addEventListener("touchend", function (e) {
      if (x0 === null) { return; }
      var dx = e.changedTouches[0].clientX - x0; x0 = null;
      if (Math.abs(dx) > 50) { step((dx < 0 ? 1 : -1) * (rtl ? -1 : 1)); }
    }, { passive: true });
    if (/^#shot-(\d+)$/.test(location.hash)) { open(+RegExp.$1 - 1, null); }
  }

  // Where the visitor came from: ?from=itch or an itch.io link.
  var cameFrom = (/[?&]from=([a-z0-9-]{1,20})/.exec(location.search) || [])[1] ||
    (/^https:\/\/([a-z0-9-]+\.)*itch\.(io|zone)\//.test(document.referrer) ? "itch" : "site");

  // Adds 1 to a daily total: a visit, a download click, a sign-up or an answer. No cookie, no id, nothing about the person.
  var noCount = location.hostname !== "hassma0k.github.io" || navigator.doNotTrack === "1" || navigator.globalPrivacyControl || navigator.webdriver;
  var src = /^(itch|indiedb|igdb|reddit|friends|game|instagram|tiktok|youtube|linkedin|snapchat|whatsapp|x|creator|steam)$/.test(cameFrom) ? cameFrom : "other";
  if (cameFrom === "site") {
    if (/^https:\/\/([a-z0-9-]+\.)*(indiedb|moddb)\.com\//.test(document.referrer)) { src = "indiedb"; }
    else if (/^https:\/\/([a-z0-9-]+\.)*igdb\.com\//.test(document.referrer)) { src = "igdb"; }
    else if (/^https:\/\/([a-z0-9-]+\.)*reddit\.com\//.test(document.referrer)) { src = "reddit"; }
    else if (/^https:\/\/([a-z0-9-]+\.)*(google|bing|duckduckgo|yandex)\.[a-z.]+\//.test(document.referrer)) { src = "search"; }
  }
  var hit = function (event) {
    if (noCount || !window.fetch) { return; }
    var f = document.getElementById("notify-form") || document.getElementById("feedback-form");
    if (!f) { return; }
    fetch(f.dataset.endpoint.replace(/[^/]+$/, "site_hit"), {
      method: "POST", keepalive: true, referrerPolicy: "no-referrer",
      headers: { "Content-Type": "application/json", "apikey": f.dataset.key },
      body: JSON.stringify({ p_site: "vowkeepers", p_page: f.dataset.lang, p_source: src, p_event: event })
    }).catch(function () {});
  };
  hit("visit");
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a[href]");
    if (!a) { return; }
    if (/_Setup\.exe$/.test(a.pathname)) { hit("windows"); }
    else if (/_Mac\.zip$/.test(a.pathname)) { hit("mac"); }
    else if (a.hostname === "store.steampowered.com") { hit("store"); }
  });

  // Notify sign-up: adds one row to our own private list. Answers "ok", "invalid" or "busy".
  var form = document.getElementById("notify-form");
  if (form && window.fetch) {
    var status = form.querySelector(".status");
    var say = function (cls, key) { status.className = "status " + cls; status.textContent = form.dataset[key]; };
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var email = form.elements.email.value.trim();
      if (form.elements.website.value) { say("ok", "success"); return; } // honeypot: pretend success
      if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { say("err", "invalid"); form.elements.email.focus(); return; }
      var btn = form.querySelector("button[type=submit]");
      btn.disabled = true; say("", "sending");
      fetch(form.dataset.endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json", "apikey": form.dataset.key },
        body: JSON.stringify({ p_email: email, p_lang: form.dataset.lang, p_source: cameFrom, p_test: form.elements.test.checked })
      }).then(function (r) { return r.json(); })
        .then(function (d) {
          if (d === "ok") { say("ok", "success"); form.reset(); hit("signup"); }
          else if (d === "invalid") { say("err", "invalid"); }
          else { throw new Error("not sent"); }
        })
        .catch(function () { say("err", "error"); })
        .then(function () { btn.disabled = false; });
    });
  }

  // Feedback form: adds one row to our own private list, same way as the sign-up.
  var fb = document.getElementById("feedback-form");
  if (fb && window.fetch) {
    var fs = fb.querySelector(".status");
    var tell = function (cls, key) { fs.className = "status " + cls; fs.textContent = fb.dataset[key]; };
    fb.addEventListener("submit", function (e) {
      e.preventDefault();
      var el = fb.elements, v = function (n) { return el[n].value.trim(); };
      if (el._honey.value) { tell("ok", "success"); return; } // honeypot: pretend success
      if (!v("what_happened")) { tell("err", "empty"); el.what_happened.focus(); return; }
      var btn = fb.querySelector("button[type=submit]");
      btn.disabled = true; tell("", "sending");
      fetch(fb.dataset.endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json", "apikey": fb.dataset.key },
        body: JSON.stringify({ p: { what: v("what_happened"), stopped: v("area"), liked: v("like"), party: v("party"), keep: v("keep"),
          class: v("class"), system: v("system_version"), gpu: v("graphics_card"), lang: fb.dataset.lang, source: cameFrom } })
      }).then(function (r) { return r.json(); })
        .then(function (d) { if (d !== "ok") { throw new Error("not sent"); } tell("ok", "success"); fb.reset(); hit("feedback"); })
        .catch(function () { tell("err", "error"); })
        .then(function () { btn.disabled = false; });
    });
  }

  // Share row: native share sheet where available, copy link everywhere.
  var row = document.querySelector(".share-row");
  if (row) {
    var canonical = document.querySelector("link[rel=canonical]");
    var url = (canonical && /^https?:/.test(canonical.href) && canonical.href.indexOf("%7B") === -1) ? canonical.href : location.href.split("#")[0];
    var text = row.dataset.text;
    var msg = row.parentNode.querySelector(".status");
    var wa = row.querySelector("[data-share=whatsapp]");
    var x = row.querySelector("[data-share=x]");
    wa.href = "https://wa.me/?text=" + encodeURIComponent(text + " " + url);
    x.href = "https://twitter.com/intent/tweet?text=" + encodeURIComponent(text) + "&url=" + encodeURIComponent(url);
    var copy = row.querySelector("[data-share=copy]");
    var nat = row.querySelector("[data-share=native]");
    if (navigator.share) {
      nat.hidden = false;
      nat.addEventListener("click", function () {
        navigator.share({ title: document.title, text: text, url: url }).catch(function () {});
      });
    }
    if (navigator.clipboard && navigator.clipboard.writeText) {
      copy.hidden = false;
      copy.addEventListener("click", function () {
        navigator.clipboard.writeText(url).then(function () {
          msg.className = "status ok";
          msg.textContent = row.dataset.copied;
        });
      });
    }
  }
})();
