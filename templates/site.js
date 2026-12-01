/* site.js —— Tool Versus 的三个交互
   1 拖画面带: 同步拖三条真实片子(文件在动, 不是动画)
   2 点红色凭证: 摊开原始读数
   3 复制 prompt: 拿去自己跑一遍
   原则: 不自动播放, 不依赖任何库, 没有 JS 时静帧照常可读。
        拖拽是用户主动发起的, 所以 prefers-reduced-motion 下依然可用。 */
(function () {
  "use strict";
  var root = document.documentElement;

  /* ── 1 拖一把 ─────────────────────────────────── */
  var strip = document.getElementById("sheet");
  if (strip) {
    var vids = Array.prototype.slice.call(strip.querySelectorAll("video"));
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

      function prime(v) {
        if (v.getAttribute("data-primed")) { return; }
        v.setAttribute("data-primed", "1");
        v.preload = "auto";
        v.load();
      }
      function seek(v, t) {
        if (v.readyState >= 1 && isFinite(v.duration) && v.duration > 0) {
          try { v.currentTime = Math.min(t, v.duration - 0.04); } catch (e) {}
        } else {
          v.addEventListener("loadedmetadata", function () {
            try { v.currentTime = Math.min(t, v.duration - 0.04); } catch (e) {}
          }, { once: true });
        }
      }
      var raf = 0, pending = 0;
      function apply(t) {
        pending = t;
        if (raf) { return; }
        raf = requestAnimationFrame(function () {
          raf = 0;
          var frac = Math.max(0, Math.min(1, pending / DUR));
          if (head) { head.style.left = (frac * 100).toFixed(2) + "%"; }
          strip.setAttribute("aria-valuenow", pending.toFixed(1));
          strip.setAttribute("aria-valuetext", pending.toFixed(1) + " seconds");
          for (var i = 0; i < vids.length; i++) { seek(vids[i], pending); }
          for (var j = 0; j < stills.length; j++) { stills[j].style.opacity = "0"; }
        });
      }
      function fromEvent(e) {
        var r = strip.getBoundingClientRect();
        var x = (e.touches ? e.touches[0].clientX : e.clientX) - r.left;
        apply(Math.max(0, Math.min(1, x / r.width)) * DUR);
      }
      var down = false;
      /* 带内还有可点的按钮(凭证)和链接。若在它们身上 setPointerCapture,
         事件会被画面带抢走, 按钮的 click 永远不触发 —— 实测踩过。 */
      function interactive(t) {
        while (t && t !== strip) {
          if (t.tagName === "BUTTON" || t.tagName === "A" || t.tagName === "INPUT") { return true; }
          t = t.parentElement;
        }
        return false;
      }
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
        else if (e.key === "Home") { apply(0); e.preventDefault(); return; }
        else if (e.key === "End") { apply(DUR); e.preventDefault(); return; }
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
      /* 提示只给一次: 拖过之后就不再打扰 */
      if (hint && matchMedia("(hover:hover)").matches === false) {
        hint.innerHTML = "<b>swipe</b> across the three frames";
      }
    }
  }

  /* ── 2 凭证摊开 ───────────────────────────────── */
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

  /* ── 3 复制 prompt ────────────────────────────── */
  var cp = document.getElementById("copy");
  if (cp) {
    cp.addEventListener("click", function () {
      var txt = cp.getAttribute("data-copy") || "";
      var note = document.getElementById("copynote");
      function done() {
        cp.textContent = "Copied";
        cp.className = "copybtn done";
        if (note) { note.textContent = "Now paste it into the tool and see whether you get what we got."; }
      }
      function legacy() {
        var ta = document.createElement("textarea");
        ta.value = txt; ta.setAttribute("readonly", "");
        ta.style.position = "fixed"; ta.style.left = "-9999px";
        document.body.appendChild(ta); ta.select();
        var ok = false;
        try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
        document.body.removeChild(ta);
        if (ok) { done(); } else if (navigator.clipboard) {
          navigator.clipboard.writeText(txt).then(done, function () { cp.textContent = "Select and copy"; });
        }
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(done, legacy);
      } else { legacy(); }
    });
  }
})();