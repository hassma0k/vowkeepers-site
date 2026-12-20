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

  // Notify sign-up: POST JSON to the FormSubmit AJAX endpoint.
  var form = document.getElementById("notify-form");
  if (form && window.fetch) {
    var status = form.querySelector(".status");
    var say = function (cls, key) { status.className = "status " + cls; status.textContent = form.dataset[key]; };
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      var name = form.elements.name.value.trim();
      var email = form.elements.email.value.trim();
      if (form.elements.website.value) { say("ok", "success"); return; } // honeypot: pretend success
      if (name.length > 80 || email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { say("err", "invalid"); form.elements.email.focus(); return; }
      var btn = form.querySelector("button[type=submit]");
      btn.disabled = true; say("", "sending");
      fetch(form.dataset.endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json", "Accept": "application/json" },
        body: JSON.stringify({ name: name, email: email, lang: form.dataset.lang, source: "site",
          _subject: "Vowkeepers: tell me when it's out", _template: "table", _honey: "" })
      }).then(function (r) { return r.json(); })
        .then(function (d) {
          if (d && String(d.success) === "true") { say("ok", "success"); form.reset(); }
          else { throw new Error("not sent"); }
        })
        .catch(function () { say("err", "error"); })
        .then(function () { btn.disabled = false; });
    });
  }

  // Feedback form: plain multipart POST; only check the total picture size first.
  var fb = document.getElementById("feedback-form");
  if (fb) {
    var files = fb.elements.screenshots, fs = document.getElementById("fb-shots-s");
    var tooBig = function () {
      var t = 0;
      for (var i = 0; i < files.files.length; i++) { t += files.files[i].size; }
      return t > (+fb.dataset.maxMb) * 1024 * 1024;
    };
    files.addEventListener("change", function () { fs.className = "status err"; fs.textContent = tooBig() ? fb.dataset.tooBig : ""; });
    fb.addEventListener("submit", function (e) {
      if (tooBig()) { e.preventDefault(); fs.className = "status err"; fs.textContent = fb.dataset.tooBig; files.focus(); }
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
