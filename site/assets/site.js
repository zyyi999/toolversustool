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

  /* 时间轴与横向翻页分开，手机滑动只切换工具。 */
  var timeline = document.getElementById('timeline');
  if (strip && timeline) {
    var videos = vidsIn(strip);
    var hint = document.getElementById('hint');
    var clock = document.getElementById('timecode');
    var instructions = hint.textContent;
    function syncFrames() {
      var seconds = timeline.valueAsNumber;
      clock.textContent = seconds.toFixed(2) + ' / ' + timeline.max + ' s';
      timeline.setAttribute('aria-valuetext', seconds.toFixed(2) + ' seconds');
      videos.forEach(function (v) {
        if (!v.error && v.readyState >= 1) { seek(v, seconds); }
      });
    }
    function fallback(v) {
      v.closest('.well').classList.add('novid');
      hint.textContent = instructions + ' Still image only: ' + videos.filter(function (clip) {
        return clip.error;
      }).map(function (clip) {
        return clip.closest('.cell').querySelector('.tool').textContent;
      }).join(', ') + '.';
      timeline.disabled = videos.every(function (clip) { return clip.error; });
    }
    timeline.parentElement.hidden = false;
    root.classList.add('scrub');
    hint.textContent = instructions + ' Move the slider to compare the same moment.';
    videos.forEach(function (v) {
      v.addEventListener('error', function () { fallback(v); });
      v.addEventListener('loadedmetadata', function () {
        if (v.duration > 0 && v.duration < Number(timeline.max)) {
          timeline.max = String(Math.floor(v.duration * 100) / 100);
        }
        syncFrames();
      });
      if (v.error) { fallback(v); } else { v.preload = 'metadata'; }
    });
    timeline.addEventListener('input', syncFrames);
    syncFrames();
    function dragFrame(e) {
      var rect = strip.getBoundingClientRect();
      timeline.value = (e.clientX - rect.left) / rect.width * Number(timeline.max);
      syncFrames();
    }
    strip.addEventListener('pointerdown', function (e) {
      if (e.button !== 0 || !e.target.closest('.well') || strip.scrollWidth > strip.clientWidth) { return; }
      strip.setPointerCapture(e.pointerId);
      dragFrame(e);
    });
    strip.addEventListener('pointermove', function (e) {
      if (strip.hasPointerCapture(e.pointerId) && e.target === strip) { dragFrame(e); }
    });
  }

  var switcher = document.querySelector('.switcher');
  if (strip && switcher) {
    var tools = Array.from(switcher.children);
    var panels = strip.querySelectorAll('.cell');
    switcher.hidden = false;
    tools.forEach(function (button, index) {
      button.addEventListener('click', function () {
        strip.scrollLeft = panels[index].offsetLeft;
      });
    });
    strip.addEventListener('scroll', function () {
      tools.forEach(function (button, index) {
        button.setAttribute('aria-pressed', Math.abs(strip.scrollLeft - panels[index].offsetLeft) < strip.clientWidth / 2);
      });
    });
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
      root.classList.add('stage-on');
      window.gsap.registerPlugin(window.ScrollTrigger);
      var MD = 5.0;
      mvs.forEach(function (v) {
        v.addEventListener('loadeddata', function () { v.closest('.mcell').classList.add('ready'); });
        v.preload = "metadata";
        v.addEventListener("error", function () {
          var w = v.closest ? v.closest(".mcell") : v.parentNode;
          if (w) { w.classList.remove('ready'); }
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

  /* 目录默认完整显示，无脚本时仍能打开所有文章。 */
  var filters = document.querySelector('.filters');
  if (filters) {
    var query = document.getElementById('query');
    var source = document.getElementById('source');
    var rows = Array.from(document.querySelectorAll('.ledger .lrow'));
    function filterChecks() {
      var term = query.value.trim().toLowerCase();
      var matches = 0;
      rows.forEach(function (row) {
        var kind = row.querySelector('.tag.live') ? 'run' : 'docs';
        row.hidden = (source.value && source.value !== kind) || !row.textContent.toLowerCase().includes(term);
        if (!row.hidden) { matches++; }
      });
      document.getElementById('results').textContent = matches ? matches + ' of ' + rows.length : 'No matches. Try another tool.';
    }
    filters.hidden = false;
    query.addEventListener('input', filterChecks);
    source.addEventListener('change', filterChecks);
    document.getElementById('reset').addEventListener('click', function () {
      query.value = source.value = '';
      filterChecks();
      query.focus();
    });
    filterChecks();
  }

  /* ── 5 复制 prompt ────────────────────────────── */
  var cp = document.getElementById("copy");
  if (cp) {
    cp.hidden = !cp.dataset.copy;
    cp.addEventListener("click", function () {
      var txt = cp.getAttribute("data-copy") || "";
      var note = document.getElementById("copynote");
      function done() {
        cp.textContent = "Copied";
        cp.className = "btn ghost done";
        if (note) { note.textContent = "Prompt copied."; }
      }
      function legacy() {
        var ta = document.createElement("textarea");
        ta.value = txt; ta.setAttribute("readonly", "");
        ta.style.position = "fixed"; ta.style.left = "-9999px";
        document.body.appendChild(ta); ta.select();
        var okc = false;
        try { okc = document.execCommand("copy"); } catch (e) { okc = false; }
        document.body.removeChild(ta);
        cp.focus();
        if (okc) { done(); } else {
          window.getSelection().selectAllChildren(document.querySelector('.prompt .txt, .pp .q'));
          if (!note) { cp.textContent = 'Copy selected text'; return; }
          note.textContent = 'Copy the selected text manually.';
        }
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(txt).then(done, legacy);
      } else { legacy(); }
    });
  }
})();