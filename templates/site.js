/* site.js —— Tool Versus 的动效与交互
   1 首屏入场: 三格像 contact sheet 一样依次落地, 1.1s 站定, 之后整页不再动
   2 拖画面带: 三路真实片子同步 seek(文件在动, 不是动画)
   3 滚动即播放: 文章页舞台内, 画面钉住, 滚动进度推 currentTime
   4 点红色凭证: 摊开原始读数
   5 复制 prompt: 拿去自己跑一遍
   原则: 不自动播放, 不劫持滚动, 不做逐块淡入。GSAP 缺席或 prefers-reduced-motion
        时全部退回静帧, 页面照常读 —— 降级路径是设计的一部分, 不是补丁。 */
(function () {
  "use strict";
  var root = document.documentElement;
  var reduce = window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches;
  var hasGsap = typeof window.gsap !== "undefined";

  function prime(v) {
    if (v.getAttribute("data-primed")) { return; }
    v.setAttribute("data-primed", "1");
    v.preload = "auto";
    v.load();
  }
  function seek(v, t) {
    if (v.readyState >= 1 && isFinite(v.duration) && v.duration > 0) {
      try { v.currentTime = Math.max(0, Math.min(t, v.duration - 0.04)); } catch (e) {}
    } else {
      v.addEventListener("loadedmetadata", function () {
        try { v.currentTime = Math.max(0, Math.min(t, v.duration - 0.04)); } catch (e) {}
      }, { once: true });
    }
  }
  function vidsIn(scope) {
    return Array.prototype.slice.call(scope.querySelectorAll("video"));
  }

  /* ── 1 首屏入场 ───────────────────────────────── */
  var strip = document.getElementById("sheet");
  if (strip && hasGsap && !reduce) {
    var cells = Array.prototype.slice.call(strip.querySelectorAll(".cell"));
    if (cells.length) {
      root.className += " js-ent";
      window.gsap.to(cells, {
        opacity: 1, duration: .5, ease: "power2.out", stagger: .18, delay: .1,
        onComplete: function () { root.className = root.className.replace(" js-ent", ""); }
      });
      var claim = document.querySelector(".claim");
      if (claim) {
        window.gsap.fromTo(claim, { opacity: 0, y: 14 },
          { opacity: 1, y: 0, duration: .55, ease: "power2.out" });
      }
    }
  }

  /* ── 2 拖一把 ─────────────────────────────────── */
  if (strip) {
    var vids = vidsIn(strip);
    var stills = Array.prototype.slice.call(strip.querySelectorAll("img.still"));
    var head = document.getElementById("head");
    var hint = document.getElementById("hint");
    var DUR = 5.0;

    if (!vids.length) { strip.removeAttribute("tabindex"); strip.removeAttribute("role"); }
    else {
      root.className += " scrub";
      vids.forEach(function (v) {
        v.preload = "metadata";
        /* 解码失败(或该浏览器不认 h264)就把这一格退回静帧, 不能留个黑洞 */
        v.addEventListener("error", function () {
          var w = v.closest ? v.closest(".well") : v.parentNode;
          if (w) { w.className += " novid"; }
        });
        v.addEventListener("loadedmetadata", function () {
          if (isFinite(v.duration) && v.duration > 0) { DUR = Math.min(DUR, v.duration); }
        });
      });

      function apply(t) {
        var frac = Math.max(0, Math.min(1, t / DUR));
        if (head) { head.style.left = (frac * 100).toFixed(2) + "%"; }
        strip.setAttribute("aria-valuenow", t.toFixed(1));
        strip.setAttribute("aria-valuetext", t.toFixed(1) + " seconds");
        for (var i = 0; i < vids.length; i++) { seek(vids[i], t); }
        for (var j = 0; j < stills.length; j++) { stills[j].style.opacity = "0"; }
      }
      function fromEvent(e) {
        var r = strip.getBoundingClientRect();
        var x = (e.touches ? e.touches[0].clientX : e.clientX) - r.left;
        apply(Math.max(0, Math.min(1, x / r.width)) * DUR);
      }
      /* 带内还有可点的按钮(凭证)。若在它们身上 setPointerCapture, 事件会被画面带
         抢走, 按钮的 click 永远不触发 —— 实测踩过。 */
      function interactive(t) {
        while (t && t !== strip) {
          if (t.tagName === "BUTTON" || t.tagName === "A" || t.tagName === "INPUT") { return true; }
          t = t.parentElement;
        }
        return false;
      }
      var down = false;
      strip.addEventListener("pointerdown", function (e) {
        if (interactive(e.target)) { return; }
        down = true;
        vids.forEach(prime);
        if (hint) { hint.classList.add("gone"); }
        fromEvent(e);
        if (strip.setPointerCapture) { try { strip.setPointerCapture(e.pointerId); } catch (err) {} }
      });
      strip.addEventListener("pointermove", function (e) { if (down) { fromEvent(e); } });
      strip.addEventListener("pointerup", function () { down = false; });
      strip.addEventListener("pointercancel", function () { down = false; });
      strip.addEventListener("keydown", function (e) {
        var step = 0;
        if (e.key === "ArrowRight") { step = 0.25; }
        else if (e.key === "ArrowLeft") { step = -0.25; }
        else if (e.key === "Home") { vids.forEach(prime); apply(0); e.preventDefault(); return; }
        else if (e.key === "End") { vids.forEach(prime); apply(DUR); e.preventDefault(); return; }
        if (!step) { return; }
        e.preventDefault();
        vids.forEach(prime);
        if (hint) { hint.classList.add("gone"); }
        /* 注意: parseFloat("0.0") || 2 会把 0 当假值, 按 Home 之后再按箭头会跳回中段。
           必须用 isFinite 判, 不能用 || 兜默认值。 */
        var cur = parseFloat(strip.getAttribute("aria-valuenow"));
        if (!isFinite(cur)) { cur = 2; }
        apply(Math.max(0, Math.min(DUR, cur + step)));
      });
      if (hint && window.matchMedia && matchMedia("(hover:hover)").matches === false) {
        hint.innerHTML = "<b>swipe</b> across the " + (cells.length === 3 ? "three" : cells.length) + " frames";
      }
    }
  }

  /* ── 3 滚动即播放(文章页舞台) ────────────────────
     只在 >=1024、非 reduced-motion、GSAP 在场时启用。
     舞台高度自带边界, 页面其余部分照常滚, 不做任何 scroll-jacking。 */
  var stage = document.querySelector(".stage");
  if (stage) {
    var mvs = vidsIn(stage);
    var mhead = stage.querySelector(".mhead");
    var mpct = stage.querySelector(".mpct");
    var ok = hasGsap && !reduce && window.innerWidth >= 1024 &&
             typeof window.ScrollTrigger !== "undefined" && mvs.length;
    if (!ok) {
      root.className += " no-moment";
    } else {
      window.gsap.registerPlugin(window.ScrollTrigger);
      var MD = 5.0;
      mvs.forEach(function (v) {
        v.preload = "metadata";
        v.addEventListener("error", function () {
          var w = v.closest ? v.closest(".mcell") : v.parentNode;
          if (w) { w.style.display = "none"; }
        });
        v.addEventListener("loadedmetadata", function () {
          if (isFinite(v.duration) && v.duration > 0) { MD = Math.min(MD, v.duration); }
        });
      });
      var last = -1;
      window.ScrollTrigger.create({
        trigger: stage,
        start: "top top",
        end: "bottom bottom",
        onUpdate: function (self) {
          var pr = self.progress;
          if (Math.abs(pr - last) < 0.004) { return; }   /* 防抖: 别每帧都 seek */
          last = pr;
          var t = pr * MD;
          for (var i = 0; i < mvs.length; i++) { prime(mvs[i]); seek(mvs[i], t); }
          if (mhead) { mhead.style.left = (pr * 100).toFixed(1) + "%"; }
          /* 标签用 translateX(-50%) 居中在播放头上, 进度 0% 时会探出视口 8px 造成横向溢出。
             播放头本身走满 0-100, 标签位置夹在 4-96% 之间。 */
          if (mpct) {
            var lp = Math.max(4, Math.min(96, pr * 100));
            mpct.style.left = lp.toFixed(1) + "%";
            mpct.textContent = Math.round(pr * 100) + "%";
          }
        }
      });
    }
  }

  /* ── 4 凭证摊开 ───────────────────────────────── */
  var stamps = document.querySelectorAll("button.stamp");
  Array.prototype.forEach.call(stamps, function (b) {
    var box = b.nextElementSibling;
    if (!box || String(box.className).indexOf("receipt") < 0) { return; }
    b.addEventListener("click", function () {
      var open = b.getAttribute("aria-expanded") === "true";
      b.setAttribute("aria-expanded", open ? "false" : "true");
      box.className = open ? "receipt" : "receipt on";
    });
  });

  /* ── 5 复制 prompt ────────────────────────────── */
  var cp = document.getElementById("copy");
  if (cp) {
    cp.addEventListener("click", function () {
      var txt = cp.getAttribute("data-copy") || "";
      var note = document.getElementById("copynote");
      function done() {
        cp.textContent = "Copied";
        cp.className = "btn ghost done";
        if (note) { note.textContent = "Now paste it into the tool and see whether you get what we got."; }
      }
      function legacy() {
        var ta = document.createElement("textarea");
        ta.value = txt; ta.setAttribute("readonly", "");
        ta.style.position = "fixed"; ta.style.left = "-9999px";
        document.body.appendChild(ta); ta.select();
        var okc = false;
        try { okc = document.execCommand("copy"); } catch (e) { okc = false; }
        document.body.removeChild(ta);
        if (okc) { done(); } else if (navigator.clipboard) {
          navigator.clipboard.writeText(txt).then(done, function () { cp.textContent = "Select and copy"; });
        }
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(done, legacy);
      } else { legacy(); }
    });
  }
})();