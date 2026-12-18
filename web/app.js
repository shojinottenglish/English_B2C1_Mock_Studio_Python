/* ============================================================================
   University Intermediate English Mock Studio (CEFR B2-C1) — Frontend Application (Zero-Dependency Vanilla JS)
   ============================================================================ */
(() => {
  "use strict";

  const MAX_SKILL_SCORE = 750;
  const MAX_TOTAL_SCORE = 2250;
  const PASS_SCORE = 1792;
  const BORDER_SCORE = 1740;
  const WRITTEN_MINUTES = 90;
  const LISTENING_MINUTES = 29;
  const READING_TOTAL = 31;
  const LISTENING_TOTAL = 29;
  const OBJECTIVE_TOTAL = READING_TOTAL + LISTENING_TOTAL; // 60
  const SUMMARY_MIN_WORDS = 60;
  const SUMMARY_MAX_WORDS = 70;
  const ESSAY_MIN_WORDS = 120;
  const ESSAY_MAX_WORDS = 150;

  // --------------------------------------------------------------------------
  // Global State
  // --------------------------------------------------------------------------
  const state = {
    view: "dashboard",
    bootstrap: null,
    exams: [],
    kpi: {},
    settings: {
      target_exam_date: "2027-01-24",
      student_name: "",
      theme: "light",
      font_size: "std",
      voice_engine: "auto",
      en_female_voice: "en-US-AvaMultilingualNeural",
      en_male_voice: "en-US-AndrewMultilingualNeural",
      en_narrator_voice: "en-US-BrianMultilingualNeural",
      ja_voice: "ja-JP-NanamiNeural",
      speech_rate: 1.0,
      ja_speech_rate: 1.05,
      click_to_read: true,
      bilingual_speech: true,
      docx_font: "biz_udpgothic",
      docx_orientation: "portrait",
    },
    ttsStatus: {
      neural_available: false,
      en_voices: [],
      ja_voices: [],
      cache_files: 0,
    },
    mistakes: [],
    vocabDeck: [],
    vocabProgress: {},
    analysisData: null,

    // Dashboard filter state
    dashFilter: "all",
    dashSearch: "",

    // Active Exam Session
    activeExam: null,
    session: {
      exam_id: null,
      mode: "exam", // "exam" | "practice"
      reading: {},
      listening: {},
      writing: { summary: "", essay: "" },
      bookmarks: [],
      current_section: "part1",
      timer: {
        written_remaining: WRITTEN_MINUTES * 60,
        listening_remaining: LISTENING_MINUTES * 60,
        free_elapsed: 0,
        active_phase: "written",
      },
      updated_at: null,
    },
    dirty: false,
    timerRunning: false,
    timerInterval: null,
    timerAlert10Fired: false,
    timerAlert5Fired: false,
    autosaveInterval: null,
    liveWritingFeedback: { summary: null, essay: null },
    writingShowSourceTrans: false,
    writingShowModel: { summary: false, essay: false },

    // Listening Studio State
    listeningMode: "single", // "single" | "full"
    listeningSpeed: 1.0,
    listeningShowScripts: {},
    listeningPlayedOnce: {},
    realLifePreRead: { number: null, remaining: 0 },
    fullPlayActive: false,
    fullPlayAbort: false,
    fullPlayNowText: "",

    // Review View State
    reviewExamId: null,
    reviewExamData: null,
    reviewResult: null,
    reviewSectionTab: "reading", // "reading" | "writing" | "listening"
    reviewFilter: "all", // "all" | "wrong" | "bookmarked"
    reviewShowTrans: {},
    reviewSelfScores: {
      summary: { content: 3, structure: 3, vocabulary: 3, grammar: 3 },
      essay: { content: 3, structure: 3, vocabulary: 3, grammar: 3 },
    },

    // Mistake Notebook State
    mistakeSectionFilter: "all",
    mistakeStatusFilter: "unresolved",
    mistakeRetrySelections: {},

    // Vocab Dojo State
    dojoSubtab: "flashcards",
    vocabFilterCat: "all",
    vocabFilterStatus: "all",
    vocabSearch: "",
    flashcardIndex: 0,
    flashcardFlipped: false,
    quizState: null,

    // Modal Context
    docxModalExamId: null,

    // License & Protection State
    license: null,
    licenseModalTab: "issue", // "issue" | "verify" | "log"
    licenseIssuedResult: null,
    licenseVerifyInput: "",
    licenseVerifyResult: null,
    licenseVerifyError: "",
    licenseLogItems: [],
    licenseLogLoading: false,
    licenseLogLoaded: false,
    antiCopyBound: false,
    watermarkObserver: null,
  };

  const SECTION_ORDER = [
    "part1",
    "part2",
    "part3",
    "writing_summary",
    "writing_essay",
    "listening_part1",
    "listening_part2",
    "listening_part3",
  ];

  const CATEGORY_LABELS = {
    vocab_verb: "動詞",
    vocab_noun: "名詞",
    vocab_adj_adv: "形容詞・副詞",
    idiom: "熟語・句動詞",
    grammar: "文法・語法",
    reading: "長文語彙",
    listening: "リスニング語彙",
    writing_expr: "英作文表現",
  };

  // --------------------------------------------------------------------------
  // DOM Helpers & Utilities
  // --------------------------------------------------------------------------
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function escHtml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function countWords(text) {
    const matches = String(text || "").match(/[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*/g);
    return matches ? matches.length : 0;
  }

  function formatMMSS(totalSeconds) {
    const sec = Math.max(0, Math.floor(Number(totalSeconds) || 0));
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function formatTimestamp(iso) {
    if (!iso) return "";
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return String(iso);
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      const ss = String(d.getSeconds()).padStart(2, "0");
      return `${hh}:${mm}:${ss}`;
    } catch {
      return String(iso);
    }
  }

  function daysUntil(dateStr) {
    if (!dateStr) return null;
    const parts = String(dateStr).split("-").map(Number);
    if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
    const target = new Date(parts[0], parts[1] - 1, parts[2]);
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    return Math.ceil((target.getTime() - today.getTime()) / (1000 * 60 * 60 * 24));
  }

  function highlightBlanks(text) {
    const safe = escHtml(text);
    return safe
      .replace(/\(\s*(\d{1,2})\s*\)/g, '<span class="blank-badge">( $1 )</span>')
      .replace(/\(\s{2,}\)/g, '<span class="blank-badge">( &nbsp;&nbsp;&nbsp;&nbsp; )</span>');
  }

  function normalizeSpeaker(speaker) {
    const s = String(speaker || "").trim().toLowerCase();
    if (s === "m" || s === "man" || s === "male") {
      return { code: "M", label: "Man", gender: "M" };
    }
    return { code: "W", label: "Woman", gender: "F" };
  }

  function normalizeGender(g) {
    const s = String(g || "").trim().toLowerCase();
    return s === "m" || s === "male" || s === "man" ? "M" : "F";
  }

  function getScaledFromResult(res) {
    if (!res || typeof res !== "object") return null;
    let raw = null;
    if (res.scaled && typeof res.scaled === "object") raw = res.scaled;
    else if (res.scaled_scores && typeof res.scaled_scores === "object") raw = res.scaled_scores;
    else if (res.scaled_score && typeof res.scaled_score === "object") raw = res.scaled_score;
    else {
      for (const val of Object.values(res)) {
        if (val && typeof val === "object" && "total" in val && "reading" in val && "writing" in val && "listening" in val) {
          raw = val;
          break;
        }
      }
    }
    if (!raw) return null;
    const total = Number(raw.total || 0);
    const reading = Number(raw.reading || 0);
    const writing = Number(raw.writing || 0);
    const listening = Number(raw.listening || 0);
    const maxTotal = Number(raw.max_total || MAX_TOTAL_SCORE);
    const maxSkill = Number(raw.max_skill || MAX_SKILL_SCORE);
    const passThreshold = Number(raw.pass_threshold || PASS_SCORE);
    const gap = raw.gap_to_pass !== undefined ? Number(raw.gap_to_pass) : total - passThreshold;
    const passed = raw.passed !== undefined ? Boolean(raw.passed) : total >= passThreshold;
    const passBand =
      raw.pass_band ||
      (total >= passThreshold + 80
        ? "余裕合格圏"
        : passed
        ? "合格圏"
        : total >= BORDER_SCORE
        ? "合格ライン直前"
        : "強化フェーズ");
    return {
      ...raw,
      total,
      reading,
      writing,
      listening,
      max_total: maxTotal,
      max_skill: maxSkill,
      pass_threshold: passThreshold,
      gap_to_pass: gap,
      passed,
      pass_band: passBand,
    };
  }

  function getKpiScaled(kpi, prefix) {
    if (!kpi || typeof kpi !== "object") return null;
    const direct = kpi[`${prefix}_scaled`];
    if (direct != null && Number.isFinite(Number(direct))) return Number(direct);
    const wantPrefix = `${prefix}_`;
    for (const [k, v] of Object.entries(kpi)) {
      if (k.startsWith(wantPrefix) && !k.includes("count") && !k.includes("rate") && v != null && Number.isFinite(Number(v))) {
        return Number(v);
      }
    }
    return null;
  }

  function getExamScore(ex) {
    if (!ex || typeof ex !== "object") return null;
    if (ex.latest_scaled != null && Number.isFinite(Number(ex.latest_scaled))) return Number(ex.latest_scaled);
    for (const [k, v] of Object.entries(ex)) {
      if (k.startsWith("latest_") && k !== "latest_passed" && v != null && typeof v === "number" && Number.isFinite(v)) {
        return v;
      }
    }
    return null;
  }

  function getListeningPart1(exam) {
    return (exam && exam.listening && Array.isArray(exam.listening.part1)) ? exam.listening.part1 : [];
  }

  function getListeningPart2Passages(exam) {
    const raw = (exam && exam.listening && Array.isArray(exam.listening.part2)) ? exam.listening.part2 : [];
    if (!raw.length) return [];
    // Canonical schema: 6 passages A..F each with `.questions` array (2 Qs)
    if (Array.isArray(raw[0].questions)) {
      return raw.map((psg, idx) => ({
        label: psg.label || String.fromCharCode(65 + idx),
        title: psg.title || `Passage ${psg.label || String.fromCharCode(65 + idx)}`,
        speaker_gender: psg.speaker_gender || (idx % 2 === 0 ? "female" : "male"),
        passage: psg.passage || "",
        passage_ja: psg.passage_ja || "",
        questions: Array.isArray(psg.questions) ? psg.questions : [],
      }));
    }
    // Defensive fallback if flat items were provided
    return raw.map((it, idx) => ({
      label: it.label || String(idx + 1),
      title: it.title || `No.${it.number}`,
      speaker_gender: it.speaker_gender || "female",
      passage: it.passage || "",
      passage_ja: it.passage_ja || "",
      questions: [it],
    }));
  }

  function getListeningPart3(exam) {
    return (exam && exam.listening && Array.isArray(exam.listening.part3)) ? exam.listening.part3 : [];
  }

  function getAllListeningAudioUnits(exam) {
    const units = [];
    for (const it of getListeningPart1(exam)) {
      units.push({ part: 1, number: Number(it.number), label: null, item: it });
    }
    for (const psg of getListeningPart2Passages(exam)) {
      const firstQ = (psg.questions && psg.questions[0]) || {};
      units.push({ part: 2, number: Number(firstQ.number || 13), label: psg.label, item: psg });
    }
    for (const it of getListeningPart3(exam)) {
      units.push({ part: 3, number: Number(it.number), label: null, item: it });
    }
    return units;
  }

  const POINT_STOPWORDS = new Set(["and", "or", "the", "of", "in", "to", "for", "on", "with", "by", "at", "from", "its", "their"]);

  function detectUsedPoints(text, points, serverUsed = null) {
    const pts = Array.isArray(points) ? points : [];
    const lower = String(text || "").toLowerCase();
    const tokens = new Set(lower.match(/[a-z]+/g) || []);
    const serverSet = new Set(
      Array.isArray(serverUsed)
        ? serverUsed.map((x) => String(typeof x === "string" ? x : (x && x.point) || "").toLowerCase())
        : []
    );

    return pts.map((pt) => {
      const ptStr = String(pt || "");
      const ptLower = ptStr.toLowerCase();
      if (serverSet.has(ptLower)) return { point: ptStr, used: true };
      if (!lower.trim()) return { point: ptStr, used: false };
      if (lower.includes(ptLower)) return { point: ptStr, used: true };

      const words = (ptLower.match(/[a-z]+/g) || []).filter((w) => w.length >= 3 && !POINT_STOPWORDS.has(w));
      if (!words.length) return { point: ptStr, used: false };

      const matched = words.some((w) => {
        if (tokens.has(w)) return true;
        const stem = w.length >= 6 ? w.slice(0, Math.min(w.length - 1, 5)) : w.length >= 4 ? w.slice(0, 4) : w;
        if (stem.length < 4) return false;
        for (const t of tokens) {
          if (t.startsWith(stem)) return true;
        }
        return false;
      });
      return { point: ptStr, used: matched };
    });
  }

  function showToast(msg, type = "info", duration = 3400) {
    const container = $("#toast-container");
    if (!container) return;
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transition = "opacity 0.25s ease";
      setTimeout(() => el.remove(), 260);
    }, duration);
  }

  function openConfirm(title, bodyHtml, okLabel = "実行する") {
    return new Promise((resolve) => {
      const modal = $("#confirm-modal");
      $("#confirm-modal-title").textContent = title;
      $("#confirm-modal-body").innerHTML = bodyHtml;
      const okBtn = $("#confirm-modal-ok");
      const cancelBtn = $("#confirm-modal-cancel");
      const closeBtn = $("#confirm-modal-close");
      okBtn.textContent = okLabel;
      modal.classList.remove("hidden");

      const cleanup = (val) => {
        modal.classList.add("hidden");
        okBtn.onclick = null;
        cancelBtn.onclick = null;
        closeBtn.onclick = null;
        resolve(val);
      };
      okBtn.onclick = () => cleanup(true);
      cancelBtn.onclick = () => cleanup(false);
      closeBtn.onclick = () => cleanup(false);
    });
  }

  async function copyToClipboard(text) {
    const val = String(text || "");
    if (!val) return false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(val);
        return true;
      }
    } catch {
      // fall through to textarea fallback
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = val;
      ta.setAttribute("readonly", "");
      ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0;";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return Boolean(ok);
    } catch {
      return false;
    }
  }

  async function apiJson(url, options = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
    if (resp.status === 403 && data && data.license_locked && data.license) {
      applyLicenseState(data.license);
    }
    if (!resp.ok) {
      throw new Error(data.error || data.message || `HTTP ${resp.status}`);
    }
    return data;
  }

  // --------------------------------------------------------------------------
  // Audio Engine (edge-tts Neural MP3 Priority + Native Web Speech Fallback)
  // --------------------------------------------------------------------------
  const AudioEngine = {
    currentAudio: null,
    currentObjectUrl: null,
    playing: false,
    abortToken: 0,
    cachedBrowserVoices: [],

    initBrowserVoices() {
      if (!("speechSynthesis" in window)) return;
      const load = () => {
        this.cachedBrowserVoices = window.speechSynthesis.getVoices() || [];
      };
      load();
      window.speechSynthesis.onvoiceschanged = load;
    },

    setPlayingUI(active, label = "音声再生中") {
      this.playing = active;
      const pill = $("#header-audio-stop-btn");
      const lbl = $("#header-audio-label");
      if (!pill) return;
      if (active) {
        lbl.textContent = label;
        pill.classList.remove("hidden");
      } else {
        pill.classList.add("hidden");
      }
    },

    stop() {
      this.abortToken += 1;
      state.fullPlayActive = false;
      state.fullPlayAbort = true;
      state.realLifePreRead = { number: null, remaining: 0 };
      if (this.currentAudio) {
        try {
          this.currentAudio.pause();
          this.currentAudio.src = "";
        } catch {}
        this.currentAudio = null;
      }
      if (this.currentObjectUrl) {
        try {
          URL.revokeObjectURL(this.currentObjectUrl);
        } catch {}
        this.currentObjectUrl = null;
      }
      if ("speechSynthesis" in window) {
        try {
          window.speechSynthesis.cancel();
        } catch {}
      }
      this.setPlayingUI(false);
      updateFullPlayBanner();
      updateRealLifePreReadUI();
    },

    useNeural() {
      const mode = state.settings.voice_engine || "auto";
      if (mode === "browser") return false;
      return Boolean(state.ttsStatus && state.ttsStatus.neural_available);
    },

    pickBrowserVoice(lang, gender = "F") {
      const voices = this.cachedBrowserVoices.length
        ? this.cachedBrowserVoices
        : ("speechSynthesis" in window ? window.speechSynthesis.getVoices() : []);
      if (!voices || !voices.length) return null;

      const isJa = String(lang).toLowerCase().startsWith("ja");
      if (isJa) {
        const jaList = voices.filter((v) => /ja/i.test(v.lang));
        return (
          jaList.find((v) => /Nanami|Kyoko|O-Ren|Google 日本語/i.test(v.name)) ||
          jaList[0] ||
          null
        );
      }

      const enList = voices.filter((v) => /^en[-_]/i.test(v.lang));
      if (!enList.length) return null;

      if (gender === "M") {
        return (
          enList.find((v) => /Andrew|Guy|Daniel|Alex|David|Mark|Ryan|Arthur|George|Male/i.test(v.name)) ||
          enList.find((v) => /en-US/i.test(v.lang)) ||
          enList[0]
        );
      }
      if (gender === "N") {
        return (
          enList.find((v) => /Brian|Daniel|Alex|Google UK English Male|Samantha/i.test(v.name)) ||
          enList[0]
        );
      }
      return (
        enList.find((v) => /Ava|Jenny|Aria|Samantha|Karen|Victoria|Sonia|Zira|Google US English/i.test(v.name)) ||
        enList.find((v) => /en-US/i.test(v.lang)) ||
        enList[0]
      );
    },

    speakBrowserUtterance(text, lang = "en-US", rate = 1.0, gender = "F", token = null) {
      return new Promise((resolve) => {
        if (token !== null && token !== this.abortToken) {
          resolve(false);
          return;
        }
        if (!("speechSynthesis" in window)) {
          resolve(false);
          return;
        }
        const clean = String(text || "").trim();
        if (!clean) {
          resolve(true);
          return;
        }
        const utter = new SpeechSynthesisUtterance(clean);
        utter.lang = lang;
        utter.rate = Math.max(0.5, Math.min(2.0, Number(rate) || 1.0));
        if (gender === "M") utter.pitch = 0.92;
        else if (gender === "N") utter.pitch = 0.96;
        else utter.pitch = 1.03;

        const chosen = this.pickBrowserVoice(lang, gender);
        if (chosen) utter.voice = chosen;

        utter.onend = () => resolve(true);
        utter.onerror = () => resolve(false);
        window.speechSynthesis.speak(utter);
      });
    },

    async playBlob(blob, label, token, playbackRate = 1.0) {
      if (token !== this.abortToken) return false;
      const url = URL.createObjectURL(blob);
      this.currentObjectUrl = url;
      const audio = new Audio(url);
      const safeRate = Math.max(0.5, Math.min(2.0, Number(playbackRate) || 1.0));
      audio.playbackRate = safeRate;
      if ("preservesPitch" in audio) audio.preservesPitch = true;
      else if ("webkitPreservesPitch" in audio) audio.webkitPreservesPitch = true;
      this.currentAudio = audio;
      this.setPlayingUI(true, label);

      return new Promise((resolve) => {
        audio.onended = () => {
          if (this.currentAudio === audio) {
            this.currentAudio = null;
            this.setPlayingUI(false);
          }
          URL.revokeObjectURL(url);
          if (this.currentObjectUrl === url) this.currentObjectUrl = null;
          resolve(true);
        };
        audio.onerror = () => {
          if (this.currentAudio === audio) {
            this.currentAudio = null;
            this.setPlayingUI(false);
          }
          URL.revokeObjectURL(url);
          resolve(false);
        };
        audio.play().catch(() => {
          if (this.currentAudio === audio) {
            this.currentAudio = null;
            this.setPlayingUI(false);
          }
          resolve(false);
        });
      });
    },

    _listeningBlobCache: new Map(),
    _listeningInflight: new Map(),

    _listeningCacheKey(examId, part, number, label = "", pauseSec = 0) {
      return [
        examId,
        part,
        label || number,
        part === 2 ? pauseSec : 0,
        state.settings.en_female_voice || "",
        state.settings.en_male_voice || "",
        state.settings.en_narrator_voice || "",
      ].join("|");
    },

    async fetchListeningBlob(examId, part, number, timeoutMs = 15000, extra = {}) {
      if (!this.useNeural()) return null;
      const label = extra.label || "";
      const pauseSec = part === 2 && extra.pauseSeconds ? Number(extra.pauseSeconds) : 0;
      const key = this._listeningCacheKey(examId, part, number, label, pauseSec);
      if (this._listeningBlobCache.has(key)) {
        return this._listeningBlobCache.get(key);
      }
      if (this._listeningInflight.has(key)) {
        return this._listeningInflight.get(key);
      }

      const promise = (async () => {
        const controller = new AbortController();
        const timerId = setTimeout(() => controller.abort(), timeoutMs);
        try {
          const payload = {
            exam_id: examId,
            part,
            number,
            rate: 1.0,
            pause_seconds: pauseSec,
            voice_prefs: {
              female: state.settings.en_female_voice,
              male: state.settings.en_male_voice,
              narrator: state.settings.en_narrator_voice,
            },
          };
          if (label) payload.label = label;
          const resp = await fetch("/api/tts/listening-item", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            signal: controller.signal,
            body: JSON.stringify(payload),
          });
          if (!resp.ok) return null;
          const blob = await resp.blob();
          if (blob && blob.size > 0) {
            if (this._listeningBlobCache.size >= 60) {
              const oldest = this._listeningBlobCache.keys().next().value;
              if (oldest) this._listeningBlobCache.delete(oldest);
            }
            this._listeningBlobCache.set(key, blob);
            return blob;
          }
          return null;
        } catch {
          return null;
        } finally {
          clearTimeout(timerId);
          this._listeningInflight.delete(key);
        }
      })();

      this._listeningInflight.set(key, promise);
      return promise;
    },

    prefetchListeningItems(examId, specs) {
      if (!this.useNeural() || !Array.isArray(specs)) return;
      for (const sp of specs) {
        if (!sp || (!sp.number && !sp.label)) continue;
        this.fetchListeningBlob(examId, sp.part, sp.number || 1, 20000, { label: sp.label || "" }).catch(() => {});
      }
    },

    async warmUpExamListening(exam, onProgress = null) {
      if (!exam || !this.useNeural()) return { ok: 0, total: 0 };
      const tasks = getAllListeningAudioUnits(exam);

      let done = 0;
      let ok = 0;
      const total = tasks.length;
      if (onProgress) onProgress(done, total);

      const concurrency = 3;
      let cursor = 0;
      async function worker() {
        while (cursor < tasks.length) {
          const idx = cursor++;
          const t = tasks[idx];
          const blob = await AudioEngine.fetchListeningBlob(exam.exam_id, t.part, t.number, 25000, {
            label: t.label || "",
          });
          done += 1;
          if (blob) ok += 1;
          if (onProgress) onProgress(done, total);
        }
      }
      await Promise.all(Array.from({ length: Math.min(concurrency, tasks.length) }, () => worker()));
      return { ok, total };
    },

    splitBilingualSegments(text) {
      const src = String(text || "").trim();
      if (!src) return [];
      const hasJa = /[\u3040-\u30ff\u3400-\u9fff]/.test(src);
      const hasEn = /[A-Za-z]{2,}/.test(src);
      if (!hasJa) return [{ lang: "en-US", text: src }];
      if (!hasEn || !state.settings.bilingual_speech) return [{ lang: "ja-JP", text: src }];

      const re = /([A-Za-z][A-Za-z0-9'’\-.,!?;:/\s]{1,}[A-Za-z0-9.!?)]|[A-Za-z]{2,})/g;
      const segs = [];
      let lastIdx = 0;
      let m;
      while ((m = re.exec(src)) !== null) {
        if (m.index > lastIdx) {
          const jaPart = src.slice(lastIdx, m.index).trim();
          if (jaPart) segs.push({ lang: "ja-JP", text: jaPart });
        }
        const enPart = m[0].trim();
        if (enPart) segs.push({ lang: "en-US", text: enPart });
        lastIdx = re.lastIndex;
      }
      if (lastIdx < src.length) {
        const tail = src.slice(lastIdx).trim();
        if (tail) segs.push({ lang: "ja-JP", text: tail });
      }
      return segs.length ? segs : [{ lang: "ja-JP", text: src }];
    },

    async speakText(text, opts = {}) {
      const clean = String(text || "").trim();
      if (!clean) return;
      this.stop();
      const token = this.abortToken;

      const lang = opts.lang || (/[\u3040-\u30ff\u3400-\u9fff]/.test(clean) ? "ja" : "en");
      const rate = opts.rate || (lang === "ja" ? state.settings.ja_speech_rate : state.settings.speech_rate);
      const bilingual = opts.bilingual !== undefined ? opts.bilingual : (lang === "ja" && state.settings.bilingual_speech);
      const voice =
        opts.voice ||
        (lang === "ja"
          ? state.settings.ja_voice
          : opts.gender === "M"
          ? state.settings.en_male_voice
          : opts.gender === "N"
          ? state.settings.en_narrator_voice
          : state.settings.en_female_voice);
      const label = opts.label || (lang === "ja" ? "日本語・バイリンガル音読" : "英語ネイティブ音読");

      if (this.useNeural()) {
        this.setPlayingUI(true, `${label} (AI生成中...)`);
        try {
          const resp = await fetch("/api/tts/speak", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              text: clean,
              lang,
              voice,
              en_voice: state.settings.en_female_voice,
              ja_voice: state.settings.ja_voice,
              rate: 1.0,
              en_rate: 1.0,
              ja_rate: 1.0,
              bilingual,
            }),
          });
          if (resp.ok && token === this.abortToken) {
            const blob = await resp.blob();
            const played = await this.playBlob(blob, label, token, rate);
            if (played) return;
          }
        } catch {
          // Fall back cleanly to Web Speech API
        }
      }

      if (token !== this.abortToken) return;
      this.setPlayingUI(true, `${label} (ブラウザ音声)`);
      const segments = bilingual ? this.splitBilingualSegments(clean) : [{ lang: lang === "ja" ? "ja-JP" : "en-US", text: clean }];
      for (const seg of segments) {
        if (token !== this.abortToken) break;
        const segRate = seg.lang === "ja-JP" ? state.settings.ja_speech_rate : (opts.rate || state.settings.speech_rate);
        await this.speakBrowserUtterance(seg.text, seg.lang, segRate, opts.gender || "F", token);
      }
      if (token === this.abortToken) this.setPlayingUI(false);
    },

    async sleepMs(ms, token, onTick = null) {
      const start = Date.now();
      while (Date.now() - start < ms) {
        if (token !== this.abortToken) return false;
        if (onTick) {
          const rem = Math.ceil((ms - (Date.now() - start)) / 1000);
          onTick(rem);
        }
        await new Promise((r) => setTimeout(r, 200));
      }
      return token === this.abortToken;
    },

    async playListeningItem(examId, part, item, opts = {}) {
      const pauseSeconds = opts.pauseSeconds !== undefined ? opts.pauseSeconds : 0;
      const preReadSeconds = opts.preReadSeconds !== undefined ? opts.preReadSeconds : 0;
      const rate = opts.rate || state.listeningSpeed || state.settings.speech_rate || 1.0;
      const keepFullFlag = Boolean(opts.fromFullMode);

      if (!keepFullFlag) {
        this.stop();
      }
      const token = this.abortToken;
      const isP2Passage = part === 2 && Array.isArray(item.questions);
      const firstNum = isP2Passage ? Number((item.questions[0] && item.questions[0].number) || 13) : Number(item.number || 1);
      const lastNum = isP2Passage && item.questions.length > 1 ? Number(item.questions[item.questions.length - 1].number) : firstNum;
      const psgLabel = isP2Passage ? String(item.label || "A") : "";
      const qLabel = isP2Passage
        ? `リスニング 第2部 Passage ${psgLabel} (No.${firstNum}–${lastNum})`
        : part === 3
        ? `リスニング 第3部 Real-Life No.${firstNum}`
        : `リスニング 第1部 No.${firstNum}`;

      // Proactively prefetch next 2 listening units in the background
      if (this.useNeural()) {
        const nextSpecs = [];
        if (Array.isArray(opts.lookaheadSpecs) && opts.lookaheadSpecs.length) {
          nextSpecs.push(...opts.lookaheadSpecs);
        } else if (state.activeExam && state.activeExam.exam_id === examId) {
          const all = getAllListeningAudioUnits(state.activeExam);
          const curIdx = all.findIndex((x) => x.part === part && (part === 2 ? x.label === psgLabel : x.number === firstNum));
          if (curIdx >= 0) {
            if (all[curIdx + 1]) nextSpecs.push(all[curIdx + 1]);
            if (all[curIdx + 2]) nextSpecs.push(all[curIdx + 2]);
          }
        }
        if (nextSpecs.length) {
          this.prefetchListeningItems(examId, nextSpecs);
        }
      }

      // Optional 10-second pre-read pause for Part 3 Real-Life Situation & Question
      if (part === 3 && preReadSeconds > 0) {
        state.realLifePreRead = { number: firstNum, remaining: preReadSeconds };
        updateRealLifePreReadUI();
        this.setPlayingUI(true, `📖 No.${firstNum} 状況・質問 先読み中 (${preReadSeconds}秒)`);
        const okWait = await this.sleepMs(preReadSeconds * 1000, token, (rem) => {
          state.realLifePreRead = { number: firstNum, remaining: rem };
          updateRealLifePreReadUI();
          if (opts.onPreReadTick) opts.onPreReadTick(rem);
        });
        state.realLifePreRead = { number: null, remaining: 0 };
        updateRealLifePreReadUI();
        if (!okWait || token !== this.abortToken) return false;
      }

      // Try AI neural multi-speaker MP3 first
      if (this.useNeural()) {
        const serverPause = isP2Passage ? (keepFullFlag ? 10 : 2) : 0;
        const cacheKey = this._listeningCacheKey(examId, part, firstNum, psgLabel, serverPause);
        const alreadyWarm = this._listeningBlobCache.has(cacheKey);
        if (!alreadyWarm) {
          this.setPlayingUI(true, `${qLabel} (AI音声を並列生成中...)`);
        }
        const blob = await this.fetchListeningBlob(examId, part, firstNum, 15000, {
          label: psgLabel,
          pauseSeconds: serverPause,
        });
        if (blob && token === this.abortToken) {
          const ok = await this.playBlob(blob, `${qLabel} (AIネイティブ音声)`, token, rate);
          if (ok) {
            if (pauseSeconds > 0 && token === this.abortToken) {
              await this.sleepMs(pauseSeconds * 1000, token, (rem) => {
                if (opts.onPauseTick) opts.onPauseTick(rem);
              });
            }
            if (!keepFullFlag && token === this.abortToken) {
              this.setPlayingUI(false);
            }
            return token === this.abortToken;
          }
        }
      }

      // Browser Web Speech multi-speaker fallback
      if (token !== this.abortToken) return false;
      this.setPlayingUI(true, `${qLabel} (ブラウザ音声)`);

      if (part === 1) {
        await this.speakBrowserUtterance(`Number ${firstNum}.`, "en-US", Math.min(1.05, rate), "N", token);
        if (!(await this.sleepMs(400, token))) return false;
        if (Array.isArray(item.dialogue)) {
          for (const turn of item.dialogue) {
            if (token !== this.abortToken) return false;
            const sp = normalizeSpeaker(turn.speaker);
            await this.speakBrowserUtterance(turn.text, "en-US", rate, sp.gender, token);
            if (!(await this.sleepMs(260, token))) return false;
          }
        }
        if (token !== this.abortToken) return false;
        await this.speakBrowserUtterance(`Question. ${item.question || ""}`, "en-US", rate, "N", token);
      } else if (part === 2) {
        const qs = isP2Passage ? item.questions : [item];
        const gender = normalizeGender(item.speaker_gender);
        if (isP2Passage) {
          await this.speakBrowserUtterance(`Passage ${psgLabel}.`, "en-US", Math.min(1.05, rate), "N", token);
          if (!(await this.sleepMs(450, token))) return false;
        }
        if (item.passage) {
          await this.speakBrowserUtterance(item.passage, "en-US", rate, gender, token);
          if (!(await this.sleepMs(550, token))) return false;
        }
        for (let qi = 0; qi < qs.length; qi++) {
          const q = qs[qi];
          if (token !== this.abortToken) return false;
          await this.speakBrowserUtterance(`Question. Number ${q.number}. ${q.question || ""}`, "en-US", rate, "N", token);
          const betweenPause = qi < qs.length - 1 ? (keepFullFlag ? 10 : 2) : pauseSeconds;
          if (betweenPause > 0 && token === this.abortToken) {
            await this.sleepMs(betweenPause * 1000, token, (rem) => {
              if (opts.onPauseTick) opts.onPauseTick(rem, q.number);
            });
          }
        }
        if (!keepFullFlag && token === this.abortToken) {
          this.setPlayingUI(false);
        }
        return token === this.abortToken;
      } else if (part === 3) {
        const gender = normalizeGender(item.speaker_gender);
        await this.speakBrowserUtterance(`Number ${firstNum}.`, "en-US", Math.min(1.05, rate), "N", token);
        if (!(await this.sleepMs(400, token))) return false;
        if (item.announcement) {
          await this.speakBrowserUtterance(item.announcement, "en-US", rate, gender, token);
          if (!(await this.sleepMs(500, token))) return false;
        }
        if (token !== this.abortToken) return false;
        await this.speakBrowserUtterance(`Question. ${item.question || ""}`, "en-US", rate, "N", token);
      }

      if (pauseSeconds > 0 && token === this.abortToken) {
        await this.sleepMs(pauseSeconds * 1000, token, (rem) => {
          if (opts.onPauseTick) opts.onPauseTick(rem, firstNum);
        });
      }

      if (!keepFullFlag && token === this.abortToken) {
        this.setPlayingUI(false);
      }
      return token === this.abortToken;
    },
  };

  // --------------------------------------------------------------------------
  // Bootstrap & Persistence
  // --------------------------------------------------------------------------
  async function loadBootstrap() {
    try {
      const data = await apiJson("/api/bootstrap");
      state.bootstrap = data;
      state.exams = data.exams || [];
      state.kpi = data.kpi || {};
      if (data.progress && data.progress.settings) {
        state.settings = { ...state.settings, ...data.progress.settings };
      }
      if (data.progress && data.progress.vocab_progress) {
        state.vocabProgress = data.progress.vocab_progress;
      }
      state.mistakes = data.mistakes || [];
      state.ttsStatus = data.tts_status || state.ttsStatus;
      state.listeningSpeed = state.settings.speech_rate || 1.0;

      applyVisualPreferences();
      applyLicenseState(
        data.license || {
          protectedMode: false,
          authorized: true,
          licenseValid: false,
          reasonCode: "DEV_MODE",
          message: "開発・管理者モード",
          machineId: "",
          antiCopyUi: false,
          watermark: false,
          watermarkText: "",
          canIssueKeys: true,
        }
      );

      if (isLicenseLocked()) {
        return;
      }

      updateHeaderStats();
      renderDashboard();
      populateExamSelectors();
    } catch (err) {
      showToast(`初期データの読み込みに失敗しました: ${err.message}`, "error", 5000);
    }
  }

  function applyVisualPreferences() {
    const html = document.documentElement;
    const theme = state.settings.theme || "light";
    const fontSize = state.settings.font_size || "std";
    html.setAttribute("data-theme", theme);
    html.setAttribute("data-font-size", fontSize);

    const themeMap = {
      light: { icon: "☀️", label: "ライト" },
      dark: { icon: "🌙", label: "ダーク" },
      "high-contrast": { icon: "👁️", label: "高コントラスト" },
    };
    const tInfo = themeMap[theme] || themeMap.light;
    const tIcon = $("#theme-icon");
    const tLabel = $("#theme-label");
    if (tIcon) tIcon.textContent = tInfo.icon;
    if (tLabel) tLabel.textContent = tInfo.label;

    $$(".segmented-mini .seg-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.fontsize === fontSize);
    });

    const reviewClickToggle = $("#review-click-read-toggle");
    if (reviewClickToggle) {
      reviewClickToggle.checked = Boolean(state.settings.click_to_read);
    }

    renderLicenseWatermark();
  }

  async function saveSettingsPatch(patch, silent = false) {
    state.settings = { ...state.settings, ...patch };
    applyVisualPreferences();
    updateHeaderStats();
    try {
      const res = await apiJson("/api/settings", {
        method: "POST",
        body: JSON.stringify(patch),
      });
      if (res.settings) {
        state.settings = { ...state.settings, ...res.settings };
      }
      if (!silent) showToast("設定を保存しました", "success", 2000);
    } catch (err) {
      if (!silent) showToast(`設定の保存に失敗しました: ${err.message}`, "error");
    }
  }

  function updateHeaderStats() {
    const days = daysUntil(state.settings.target_exam_date || "2027-01-24");
    const hdrText = $("#header-countdown-text");
    const heroDays = $("#hero-days-left");
    const dateInput = $("#target-exam-date-input");
    const paceEl = $("#hero-pace-text");

    if (dateInput && state.settings.target_exam_date) {
      dateInput.value = state.settings.target_exam_date;
    }

    if (days !== null) {
      const label = days > 0 ? `目標日まであと ${days}日` : days === 0 ? "本日が目標受験日！" : `目標日から ${Math.abs(days)}日経過`;
      if (hdrText) hdrText.textContent = label;
      if (heroDays) heroDays.textContent = days >= 0 ? String(days) : "0";

      const completed = Number(state.kpi.completed_exams_count || 0);
      const total = Number(state.kpi.total_exams_count || state.exams.length || 30);
      const remainingExams = Math.max(0, total - completed);
      if (paceEl) {
        if (remainingExams === 0) {
          paceEl.textContent = "🎉 全30回の模試を完了しました！弱点と間違いノートを総仕上げしましょう";
        } else if (days > 0) {
          const perWeek = (remainingExams / (days / 7)).toFixed(1);
          const everyDays = Math.max(1, Math.floor(days / remainingExams));
          paceEl.textContent = `残り ${remainingExams}回 → 推奨ペース：約 ${everyDays}日に1回（週 ${perWeek}回）`;
        } else {
          paceEl.textContent = `残り ${remainingExams}回 ・ 1日1回ペースで総仕上げ！`;
        }
      }
    }

    const unresolved = state.mistakes.filter((m) => !m.resolved).length;
    const badge = $("#nav-mistakes-badge");
    if (badge) {
      badge.textContent = String(unresolved);
      badge.classList.toggle("hidden", unresolved === 0);
    }

    const activeDot = $("#nav-exam-active-dot");
    if (activeDot) {
      activeDot.classList.toggle("hidden", !state.activeExam);
    }
  }

  // --------------------------------------------------------------------------
  // Navigation & View Switching
  // --------------------------------------------------------------------------
  function switchView(viewName) {
    state.view = viewName;
    $$(".nav-tab").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === viewName);
    });
    $$(".view").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `view-${viewName}`);
    });

    if (viewName === "dashboard") {
      renderDashboard();
    } else if (viewName === "exam") {
      renderExamRoom();
    } else if (viewName === "review") {
      ensureReviewViewLoaded();
    } else if (viewName === "analysis") {
      ensureAnalysisLoaded();
    } else if (viewName === "mistakes") {
      renderMistakeNotebook();
    } else if (viewName === "dojo") {
      ensureDojoLoaded();
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // --------------------------------------------------------------------------
  // VIEW 1: DASHBOARD & 30 MOCK EXAMS
  // --------------------------------------------------------------------------
  function renderDashboard() {
    const kpi = state.kpi || {};
    const total = Number(kpi.total_exams_count || state.exams.length || 30);
    const completed = Number(kpi.completed_exams_count || 0);
    const inProg = state.exams.filter((e) => e.status === "in_progress").length;

    $("#kpi-completed").textContent = String(completed);
    $("#kpi-total").textContent = `/ ${total} 回`;
    $("#kpi-completed-bar").style.width = `${total > 0 ? Math.min(100, (completed / total) * 100) : 0}%`;
    $("#kpi-in-progress-note").textContent = `途中保存: ${inProg}回 ／ 未受験: ${Math.max(0, total - completed - inProg)}回`;

    const avgScaled = getKpiScaled(kpi, "avg");
    const bestScaled = getKpiScaled(kpi, "best");
    if (avgScaled != null && avgScaled > 0) {
      $("#kpi-avg-scaled").textContent = String(Math.round(avgScaled));
      $("#kpi-scaled-bar").style.width = `${Math.min(100, (avgScaled / MAX_TOTAL_SCORE) * 100)}%`;
      const gap = Math.round(avgScaled - PASS_SCORE);
      const bestVal = bestScaled != null ? Math.round(bestScaled) : Math.round(avgScaled);
      $("#kpi-scaled-status").textContent =
        gap >= 0
          ? `✅ 合格目安(${PASS_SCORE})を +${gap}点 上回っています！（最高 ${bestVal}点）`
          : `🎯 合格目安(${PASS_SCORE})まであと ${Math.abs(gap)}点（最高 ${bestVal}点）`;
    } else {
      $("#kpi-avg-scaled").textContent = "---";
      $("#kpi-scaled-bar").style.width = "0%";
      $("#kpi-scaled-status").textContent = "模試を採点すると推定換算スコアが表示されます";
    }

    const setSkillBar = (idPrefix, val) => {
      const bar = $(`#kpi-${idPrefix}-bar`);
      const num = $(`#kpi-${idPrefix}-val`);
      if (val != null && val > 0) {
        bar.style.width = `${Math.min(100, (val / MAX_SKILL_SCORE) * 100)}%`;
        num.textContent = String(Math.round(val));
      } else {
        bar.style.width = "0%";
        num.textContent = "---";
      }
    };
    setSkillBar("r", getKpiScaled(kpi, "avg_reading"));
    setSkillBar("w", getKpiScaled(kpi, "avg_writing"));
    setSkillBar("l", getKpiScaled(kpi, "avg_listening"));

    $("#kpi-streak").textContent = String(kpi.streak_current || 0);
    const unresolved = state.mistakes.filter((m) => !m.resolved).length;
    $("#kpi-mistakes-stat").textContent = `未克服ミス: ${unresolved}問`;
    $("#kpi-vocab-stat").textContent = `習得語彙: ${kpi.mastered_vocab_count || 0}語`;
    $("#kpi-tts-badge").textContent = state.ttsStatus.neural_available
      ? "✨ AIニューラル音声 (edge-tts) 利用可能"
      : "🔊 ブラウザ標準ネイティブ音声（edge-tts未導入）";

    // Hero primary CTA
    const heroBtn = $("#hero-primary-cta");
    const draftExam = state.exams.find((e) => e.status === "in_progress");
    const nextExam = state.exams.find((e) => e.status === "unstarted") || state.exams[0];
    if (draftExam) {
      heroBtn.textContent = `▶ 第${draftExam.exam_number}回 模試を再開する`;
      heroBtn.onclick = () => startOrResumeExam(draftExam.exam_id);
    } else if (nextExam) {
      heroBtn.textContent = `🚀 第${nextExam.exam_number}回 模試を始める`;
      heroBtn.onclick = () => startOrResumeExam(nextExam.exam_id, "exam");
    } else {
      heroBtn.textContent = "模試データ準備中...";
      heroBtn.onclick = null;
    }

    renderExamGrid();
  }

  function renderExamGrid() {
    const grid = $("#exam-grid");
    if (!grid) return;

    if (!state.exams.length) {
      grid.innerHTML = `
        <div class="empty-state-card" style="grid-column:1/-1;">
          <div class="empty-icon">📚</div>
          <h3>模試データ（data/exams/exam_01.json〜exam_30.json）がまだ読み込まれていません</h3>
          <p>模試JSONファイルが配置されると、全30回の模擬試験カードがここに自動表示されます。</p>
        </div>`;
      return;
    }

    const q = state.dashSearch.trim().toLowerCase();
    const filtered = state.exams.filter((ex) => {
      if (state.dashFilter !== "all" && ex.status !== state.dashFilter) return false;
      if (!q) return true;
      const hay = `${ex.exam_number} 第${ex.exam_number}回 ${ex.title || ""} ${ex.theme_tag || ""} ${ex.essay_topic_ja || ""} ${ex.essay_topic || ""}`.toLowerCase();
      return hay.includes(q);
    });

    if (!filtered.length) {
      grid.innerHTML = `<div class="loading-placeholder" style="grid-column:1/-1;">条件に一致する模試がありません。フィルタを変更してみてください。</div>`;
      return;
    }

    grid.innerHTML = filtered
      .map((ex) => {
        const latestSc = getExamScore(ex);
        const statusLabel =
          ex.status === "completed"
            ? `採点済 (${latestSc ?? "---"}点)`
            : ex.status === "in_progress"
            ? "途中保存あり"
            : "未受験";
        const statusCls =
          ex.status === "completed"
            ? (latestSc || 0) >= PASS_SCORE
              ? "completed"
              : "fail"
            : ex.status;

        const scoreBox =
          ex.status === "completed"
            ? `<div class="exam-card-score">
                <span>換算スコア: <strong>${latestSc ?? "---"}</strong> / ${MAX_TOTAL_SCORE}</span>
                <span>${(latestSc || 0) >= PASS_SCORE ? "✅ 合格圏" : "🎯 あと" + Math.max(0, PASS_SCORE - (latestSc || 0)) + "点"}</span>
              </div>`
            : ex.status === "in_progress"
            ? `<div class="exam-card-score">
                <span>💾 最終保存: ${escHtml(formatTimestamp(ex.saved_at))}</span>
                <span>回答済: ${ex.answered_count || 0}問</span>
              </div>`
            : `<div class="exam-card-score">
                <span>筆記 ${WRITTEN_MINUTES}分 ・ リスニング ${LISTENING_MINUTES}分</span>
                <span>全${OBJECTIVE_TOTAL}問＋英作文2題</span>
              </div>`;

        const startLabel = ex.status === "in_progress" ? "▶ 再開する" : ex.status === "completed" ? "🔄 再受験" : "📝 受験開始";

        return `
          <article class="exam-card">
            <div class="exam-card-head">
              <span class="exam-num-badge">第${String(ex.exam_number).padStart(2, "0")}回</span>
              <span class="status-badge ${statusCls}">${escHtml(statusLabel)}</span>
            </div>
            <h4 class="exam-card-title">${escHtml(ex.title || `第${ex.exam_number}回 大学中級レベル英語 模擬試験`)}</h4>
            <div class="exam-card-meta">
              <span class="tag-chip accent">🏷️ ${escHtml(ex.theme_tag || "総合")}</span>
              <span class="tag-chip">難易度: ${escHtml(ex.difficulty || "標準")}</span>
            </div>
            ${scoreBox}
            <div class="exam-card-actions">
              <button type="button" class="btn btn-sm btn-primary" data-act="start-exam" data-id="${escHtml(ex.exam_id)}">${startLabel}</button>
              <button type="button" class="btn btn-sm btn-secondary" data-act="open-review" data-id="${escHtml(ex.exam_id)}">解説</button>
              <button type="button" class="btn btn-sm btn-outline redistribution-only" data-act="open-docx" data-id="${escHtml(ex.exam_id)}" title="A3二段・2ページWord出力">🖨️ Word</button>
            </div>
          </article>`;
      })
      .join("");
  }

  function populateExamSelectors() {
    const opts = state.exams
      .map((ex) => {
        const latestSc = getExamScore(ex);
        return `<option value="${escHtml(ex.exam_id)}">第${String(ex.exam_number).padStart(2, "0")}回: ${escHtml(ex.theme_tag || ex.title)} ${ex.status === "completed" ? `（スコア ${latestSc ?? "-"}）` : ""}</option>`;
      })
      .join("");

    const quickSel = $("#quick-exam-select");
    if (quickSel) quickSel.innerHTML = opts || `<option value="">模試データなし</option>`;

    const revSel = $("#review-exam-select");
    if (revSel) {
      const prev = revSel.value;
      revSel.innerHTML = opts || `<option value="">模試データなし</option>`;
      if (prev && state.exams.some((e) => e.exam_id === prev)) {
        revSel.value = prev;
      } else if (state.reviewExamId) {
        revSel.value = state.reviewExamId;
      }
    }
  }

  // --------------------------------------------------------------------------
  // VIEW 2: EXAM ROOM
  // --------------------------------------------------------------------------
  async function startOrResumeExam(examId, forcedMode = null) {
    if (!examId) return;
    AudioEngine.stop();
    stopExamTimer();

    try {
      const data = await apiJson(`/api/exams/${encodeURIComponent(examId)}`);
      state.activeExam = data.exam;
      const saved = data.session;

      if (saved && saved.exam_id === examId) {
        state.session = {
          exam_id: examId,
          mode: forcedMode || saved.mode || "exam",
          reading: { ...(saved.reading || {}) },
          listening: { ...(saved.listening || {}) },
          writing: {
            summary: (saved.writing && saved.writing.summary) || "",
            essay: (saved.writing && saved.writing.essay) || "",
          },
          bookmarks: Array.isArray(saved.bookmarks) ? [...saved.bookmarks] : [],
          current_section: SECTION_ORDER.includes(saved.current_section) ? saved.current_section : "part1",
          timer: {
            written_remaining: (saved.timer && saved.timer.written_remaining) ?? WRITTEN_MINUTES * 60,
            listening_remaining: (saved.timer && saved.timer.listening_remaining) ?? LISTENING_MINUTES * 60,
            free_elapsed: (saved.timer && saved.timer.free_elapsed) ?? 0,
            active_phase: (saved.timer && saved.timer.active_phase) || "written",
          },
          updated_at: saved.updated_at || null,
        };
        showToast(`第${state.activeExam.exam_number}回の途中保存データを復元しました`, "info");
      } else {
        state.session = {
          exam_id: examId,
          mode: forcedMode || "exam",
          reading: {},
          listening: {},
          writing: { summary: "", essay: "" },
          bookmarks: [],
          current_section: "part1",
          timer: {
            written_remaining: ((state.activeExam.estimated_time && state.activeExam.estimated_time.written_minutes) || WRITTEN_MINUTES) * 60,
            listening_remaining: ((state.activeExam.estimated_time && state.activeExam.estimated_time.listening_minutes) || LISTENING_MINUTES) * 60,
            free_elapsed: 0,
            active_phase: "written",
          },
          updated_at: null,
        };
      }

      state.dirty = false;
      state.timerAlert10Fired = false;
      state.timerAlert5Fired = false;
      state.liveWritingFeedback = { summary: null, essay: null };
      state.writingShowSourceTrans = false;
      state.writingShowModel = { summary: false, essay: false };
      state.listeningShowScripts = {};
      state.listeningPlayedOnce = {};
      state.realLifePreRead = { number: null, remaining: 0 };

      startAutosaveLoop();
      updateHeaderStats();
      switchView("exam");
    } catch (err) {
      showToast(`模試の読み込みに失敗しました: ${err.message}`, "error");
    }
  }

  function startAutosaveLoop() {
    if (state.autosaveInterval) clearInterval(state.autosaveInterval);
    state.autosaveInterval = setInterval(() => {
      if (state.activeExam && state.dirty) {
        saveSessionToServer(true);
      }
    }, 30000);
  }

  async function saveSessionToServer(isAuto = false) {
    if (!state.activeExam) return;
    try {
      const res = await apiJson("/api/save-session", {
        method: "POST",
        body: JSON.stringify(state.session),
      });
      state.dirty = false;
      state.session.updated_at = res.saved_at;
      const el = $("#autosave-status");
      if (el) el.textContent = `${isAuto ? "自動保存" : "保存済"}: ${formatTimestamp(res.saved_at)}`;
      if (!isAuto) showToast("回答とタイマーを途中保存しました", "success", 2200);
      const cat = state.exams.find((e) => e.exam_id === state.activeExam.exam_id);
      if (cat && cat.status !== "completed") {
        cat.status = "in_progress";
        cat.saved_at = res.saved_at;
      }
    } catch (err) {
      if (!isAuto) showToast(`保存に失敗しました: ${err.message}`, "error");
    }
  }

  // Timer Logic
  function startExamTimer() {
    if (state.timerRunning) return;
    state.timerRunning = true;
    const btn = $("#timer-toggle-btn");
    if (btn) btn.textContent = "⏸ 一時停止";
    state.timerInterval = setInterval(() => {
      const t = state.session.timer;
      if (t.active_phase === "free") {
        t.free_elapsed = (t.free_elapsed || 0) + 1;
      } else {
        const key = t.active_phase === "listening" ? "listening_remaining" : "written_remaining";
        if (t[key] > 0) {
          t[key] -= 1;
          if (t[key] === 600 && !state.timerAlert10Fired) {
            state.timerAlert10Fired = true;
            showToast("⏰ 残り10分です！見直しとマーク漏れを確認しましょう。", "warn", 6000);
          } else if (t[key] === 300 && !state.timerAlert5Fired) {
            state.timerAlert5Fired = true;
            showToast("⚠️ 残り5分です！解答の最終確認をしてください。", "error", 6000);
          } else if (t[key] === 0) {
            stopExamTimer();
            showToast("🔔 制限時間が終了しました。「採点して終了」を押してください。", "error", 7000);
          }
        }
      }
      state.dirty = true;
      updateTimerDisplay();
    }, 1000);
  }

  function stopExamTimer() {
    state.timerRunning = false;
    if (state.timerInterval) {
      clearInterval(state.timerInterval);
      state.timerInterval = null;
    }
    const btn = $("#timer-toggle-btn");
    if (btn) btn.textContent = "▶ 開始";
  }

  function updateTimerDisplay() {
    const disp = $("#exam-timer-display");
    if (!disp) return;
    const t = state.session.timer;
    let sec = 0;
    if (t.active_phase === "free") {
      sec = t.free_elapsed || 0;
      disp.classList.remove("warn", "danger");
    } else {
      sec = t.active_phase === "listening" ? t.listening_remaining : t.written_remaining;
      disp.classList.toggle("warn", sec <= 600 && sec > 300);
      disp.classList.toggle("danger", sec <= 300);
    }
    disp.textContent = formatMMSS(sec);

    $$(".phase-pill").forEach((b) => {
      b.classList.toggle("active", b.dataset.phase === t.active_phase);
    });
  }

  function renderExamRoom() {
    const emptyEl = $("#exam-empty-state");
    const wsEl = $("#exam-workspace");
    if (!state.activeExam) {
      emptyEl.classList.remove("hidden");
      wsEl.classList.add("hidden");
      return;
    }
    emptyEl.classList.add("hidden");
    wsEl.classList.remove("hidden");

    const ex = state.activeExam;
    $("#ecb-exam-badge").textContent = `第${ex.exam_number}回`;
    $("#ecb-exam-title").textContent = ex.title || `第${ex.exam_number}回 大学中級レベル英語 模擬試験`;

    $$(".mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === state.session.mode));
    $$(".sec-tab").forEach((b) => b.classList.toggle("active", b.dataset.section === state.session.current_section));

    const saveEl = $("#autosave-status");
    if (saveEl) {
      saveEl.textContent = state.session.updated_at
        ? `保存済: ${formatTimestamp(state.session.updated_at)}`
        : "30秒自動保存ON";
    }

    updateTimerDisplay();
    updateExamProgressIndicators();
    renderQuestionJumpGrid();
    renderExamSection();
  }

  function countAnsweredStats() {
    const rAns = Object.keys(state.session.reading).filter((k) => state.session.reading[k]).length;
    const lAns = Object.keys(state.session.listening).filter((k) => state.session.listening[k]).length;
    const wAns =
      (countWords(state.session.writing.summary) > 0 ? 1 : 0) +
      (countWords(state.session.writing.essay) > 0 ? 1 : 0);
    return { rAns, wAns, lAns };
  }

  function updateExamProgressIndicators() {
    const { rAns, wAns, lAns } = countAnsweredStats();
    const summaryEl = $("#exam-progress-summary");
    if (summaryEl) {
      summaryEl.textContent = `回答進捗：リーディング ${rAns}/${READING_TOTAL} ・ ライティング ${wAns}/2 ・ リスニング ${lAns}/${LISTENING_TOTAL}`;
    }
    const jumpBtn = $("#jump-nav-toggle-btn");
    if (jumpBtn) {
      jumpBtn.textContent = `🗺 問題ナビ (${rAns + lAns}/${OBJECTIVE_TOTAL})`;
    }

    const idx = SECTION_ORDER.indexOf(state.session.current_section);
    const prevBtn = $("#exam-prev-section-btn");
    const nextBtn = $("#exam-next-section-btn");
    if (prevBtn) prevBtn.disabled = idx <= 0;
    if (nextBtn) {
      nextBtn.textContent = idx >= SECTION_ORDER.length - 1 ? "✅ 採点して終了へ" : "次の大問へ →";
    }
  }

  function toggleBookmark(key) {
    const idx = state.session.bookmarks.indexOf(key);
    if (idx >= 0) state.session.bookmarks.splice(idx, 1);
    else state.session.bookmarks.push(key);
    state.dirty = true;
    renderQuestionJumpGrid();
    renderExamSection();
  }

  function renderQuestionJumpGrid() {
    const wrap = $("#question-jump-grid");
    if (!wrap) return;
    const bset = new Set(state.session.bookmarks || []);

    const makeCells = (nums, prefix, ansMap, secFn) =>
      nums
        .map((n) => {
          const key = `${prefix}${n}`;
          const answered = Boolean(ansMap[String(n)]);
          const flagged = bset.has(key);
          const sec = secFn(n);
          return `<button type="button" class="jump-cell ${answered ? "answered" : ""} ${flagged ? "flagged" : ""}" data-jump-sec="${sec}" data-jump-target="${key}" title="${key}">${n}${flagged ? "🚩" : ""}</button>`;
        })
        .join("");

    const rNums = Array.from({ length: READING_TOTAL }, (_, i) => i + 1);
    const lNums = Array.from({ length: LISTENING_TOTAL }, (_, i) => i + 1);
    const wSumDone = countWords(state.session.writing.summary) > 0;
    const wEssDone = countWords(state.session.writing.essay) > 0;

    wrap.innerHTML = `
      <div class="jump-group-title">リーディング（大問1: 1–18 / 大問2: 19–24 / 大問3: 25–31）</div>
      <div class="jump-cells">${makeCells(rNums, "R", state.session.reading, (n) => (n <= 18 ? "part1" : n <= 24 ? "part2" : "part3"))}</div>
      <div class="jump-group-title">ライティング（大問4 要約 60–70語 / 大問5 意見論述 120–150語）</div>
      <div class="jump-cells">
        <button type="button" class="jump-cell ${wSumDone ? "answered" : ""} ${bset.has("W4") ? "flagged" : ""}" data-jump-sec="writing_summary" data-jump-target="W4">大問4 要約</button>
        <button type="button" class="jump-cell ${wEssDone ? "answered" : ""} ${bset.has("W5") ? "flagged" : ""}" data-jump-sec="writing_essay" data-jump-target="W5">大問5 意見論述</button>
      </div>
      <div class="jump-group-title">リスニング（第1部: 1–12 / 第2部: 13–24 [A–F] / 第3部: 25–29 [Real-Life]）</div>
      <div class="jump-cells">${makeCells(lNums, "L", state.session.listening, (n) => (n <= 12 ? "listening_part1" : n <= 24 ? "listening_part2" : "listening_part3"))}</div>
    `;
  }

  function renderExamSection() {
    const body = $("#exam-section-body");
    const ex = state.activeExam;
    if (!body || !ex) return;

    const sec = state.session.current_section;
    const bset = new Set(state.session.bookmarks || []);

    if (sec === "part1") {
      const qs = (ex.reading && ex.reading.part1) || [];
      body.innerHTML = `
        <div class="section-intro-banner">
          <strong>大問1：短文の語句空所補充（1〜18）</strong> — 次の(1)から(18)までの( )に入れるのに最も適切なものを1, 2, 3, 4の中から1つ選びなさい。
        </div>
        ${qs
          .map((q) => {
            const key = `R${q.number}`;
            const sel = Number(state.session.reading[String(q.number)] || 0);
            const flagged = bset.has(key);
            const practiceHint =
              state.session.mode === "practice" && sel
                ? `<div class="explanation-box">
                    <strong>${sel === q.answer ? "✅ 正解！" : `❌ 不正解（正解: ${q.answer}）`}</strong>
                    <div>${escHtml(q.translation || "")}</div>
                    <div style="margin-top:4px;">${escHtml(q.explanation || "")}</div>
                    ${renderVocabChips(q.key_vocab)}
                  </div>`
                : "";
            return `
              <article class="question-card" id="qcard-${key}">
                <div class="q-header">
                  <span class="q-num-pill">(${q.number}) <span class="tag-chip">${escHtml(CATEGORY_LABELS[q.category] || "語彙")}</span></span>
                  <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${key}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
                </div>
                <div class="q-prompt">${highlightBlanks(q.prompt)}</div>
                <div class="choices-grid">
                  ${(q.choices || [])
                    .map((ch, idx) => {
                      const num = idx + 1;
                      let cls = sel === num ? "selected" : "";
                      if (state.session.mode === "practice" && sel) {
                        if (num === q.answer) cls += " correct";
                        else if (num === sel && sel !== q.answer) cls += " wrong";
                      }
                      return `<button type="button" class="choice-btn ${cls}" data-ans-type="reading" data-qnum="${q.number}" data-choice="${num}">
                        <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                      </button>`;
                    })
                    .join("")}
                </div>
                ${practiceHint}
              </article>`;
          })
          .join("")}`;
    } else if (sec === "part2") {
      const passages = (ex.reading && ex.reading.part2) || [];
      body.innerHTML = `
        <div class="section-intro-banner">
          <strong>大問2：長文の語句空所補充（19〜24）</strong> — 次の2つの英文（2A: 19–21・2B: 22–24）を読み、空所(19)〜(24)に入れるのに最も適切なものを1〜4から選びなさい。
        </div>
        ${passages
          .map(
            (p) => `
          <div class="passage-split">
            <div class="passage-card">
              <span class="passage-label">大問 ${escHtml(p.label)}</span>
              <h3 class="passage-title">${escHtml(p.title)}</h3>
              ${(p.paragraphs || []).map((para) => `<p class="passage-para">${highlightBlanks(para)}</p>`).join("")}
            </div>
            <div>
              ${(p.questions || [])
                .map((q) => {
                  const key = `R${q.number}`;
                  const sel = Number(state.session.reading[String(q.number)] || 0);
                  const flagged = bset.has(key);
                  return `
                    <article class="question-card" id="qcard-${key}">
                      <div class="q-header">
                        <span class="q-num-pill">空所 (${q.number})</span>
                        <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${key}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
                      </div>
                      <div class="choices-grid single-col">
                        ${(q.choices || [])
                          .map((ch, idx) => {
                            const num = idx + 1;
                            let cls = sel === num ? "selected" : "";
                            if (state.session.mode === "practice" && sel) {
                              if (num === q.answer) cls += " correct";
                              else if (num === sel && sel !== q.answer) cls += " wrong";
                            }
                            return `<button type="button" class="choice-btn ${cls}" data-ans-type="reading" data-qnum="${q.number}" data-choice="${num}">
                              <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                            </button>`;
                          })
                          .join("")}
                      </div>
                      ${
                        state.session.mode === "practice" && sel
                          ? `<div class="explanation-box"><strong>${sel === q.answer ? "✅ 正解！" : `❌ 正解: ${q.answer}`}</strong> ${escHtml(q.explanation || "")}${renderVocabChips(q.key_vocab)}</div>`
                          : ""
                      }
                    </article>`;
                })
                .join("")}
            </div>
          </div>`
          )
          .join("")}`;
    } else if (sec === "part3") {
      const passages = (ex.reading && ex.reading.part3) || [];
      body.innerHTML = `
        <div class="section-intro-banner">
          <strong>大問3：長文の内容一致選択（25〜31）</strong> — 次の2つの長文記事（3A: 25–27・3B: 28–31）を読み、質問(25)〜(31)に最も適切な答えを選びなさい。
        </div>
        ${passages
          .map((p) => {
            return `
              <div class="passage-split">
                <div class="passage-card">
                  <span class="passage-label">大問 ${escHtml(p.label)}（長文記事）</span>
                  <h3 class="passage-title">${escHtml(p.title)}</h3>
                  ${(p.paragraphs || []).map((para) => `<p class="passage-para">${escHtml(para)}</p>`).join("")}
                </div>
                <div>
                  ${(p.questions || [])
                    .map((q) => {
                      const key = `R${q.number}`;
                      const sel = Number(state.session.reading[String(q.number)] || 0);
                      const flagged = bset.has(key);
                      return `
                        <article class="question-card" id="qcard-${key}">
                          <div class="q-header">
                            <span class="q-num-pill">(${q.number})</span>
                            <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${key}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
                          </div>
                          <div class="q-prompt">${escHtml(q.question || "")}</div>
                          <div class="choices-grid single-col">
                            ${(q.choices || [])
                              .map((ch, idx) => {
                                const num = idx + 1;
                                let cls = sel === num ? "selected" : "";
                                if (state.session.mode === "practice" && sel) {
                                  if (num === q.answer) cls += " correct";
                                  else if (num === sel && sel !== q.answer) cls += " wrong";
                                }
                                return `<button type="button" class="choice-btn ${cls}" data-ans-type="reading" data-qnum="${q.number}" data-choice="${num}">
                                  <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                                </button>`;
                              })
                              .join("")}
                          </div>
                          ${
                            state.session.mode === "practice" && sel
                              ? `<div class="explanation-box">
                                  <strong>${sel === q.answer ? "✅ 正解！" : `❌ 正解: ${q.answer}`}</strong>
                                  ${q.evidence ? `<div class="evidence-box">根拠文: ${escHtml(q.evidence)}</div>` : ""}
                                  <div style="margin-top:5px;">${escHtml(q.explanation || "")}</div>
                                  ${renderVocabChips(q.key_vocab)}
                                </div>`
                              : ""
                          }
                        </article>`;
                    })
                    .join("")}
                </div>
              </div>`;
          })
          .join("")}`;
    } else if (sec === "writing_summary") {
      renderWritingSection(body, "summary");
    } else if (sec === "writing_essay") {
      renderWritingSection(body, "essay");
    } else if (sec === "listening_part1") {
      renderListeningSection(body, 1);
    } else if (sec === "listening_part2") {
      renderListeningSection(body, 2);
    } else if (sec === "listening_part3") {
      renderListeningSection(body, 3);
    }
  }

  function renderEssayPointsChipsHtml(points, text, serverUsed = null) {
    const items = detectUsedPoints(text, points, serverUsed);
    const usedCount = items.filter((x) => x.used).length;
    const goalMet = usedCount >= 2;
    return `
      <div class="points-status-header">
        <strong style="font-size:0.86rem;">POINTS（以下4つのうち2つ以上を使用）</strong>
        <span class="status-badge ${goalMet ? "completed" : usedCount === 1 ? "in_progress" : "unstarted"}">
          使用済: ${usedCount} / ${items.length || 4} ${goalMet ? "✅ 目標クリア" : "（目標 2つ以上）"}
        </span>
      </div>
      <div class="points-chip-grid">
        ${items
          .map(
            (it) => `<button type="button" class="point-chip ${it.used ? "used" : ""}" data-speak-en="${escHtml(it.point)}" title="クリックで英語発音を確認">
              <span class="point-dot">${it.used ? "✅" : "○"}</span>
              <span>${escHtml(it.point)}</span>
            </button>`
          )
          .join("")}
      </div>`;
  }

  function updateEssayPointsUI(spec) {
    const box = $("#essay-points-live");
    if (!box || !spec) return;
    const fb = state.liveWritingFeedback.essay;
    const serverUsed = fb && (fb.points_used || fb.matched_points || null);
    box.innerHTML = renderEssayPointsChipsHtml(spec.points || [], state.session.writing.essay || "", serverUsed);
  }

  function renderWritingSection(body, task) {
    const ex = state.activeExam;
    const spec = (ex.writing && ex.writing[task]) || {};
    const text = state.session.writing[task] || "";
    const minW = (spec.word_limit && spec.word_limit.min) || (task === "summary" ? SUMMARY_MIN_WORDS : ESSAY_MIN_WORDS);
    const maxW = (spec.word_limit && spec.word_limit.max) || (task === "summary" ? SUMMARY_MAX_WORDS : ESSAY_MAX_WORDS);
    const key = task === "summary" ? "W4" : "W5";
    const flagged = (state.session.bookmarks || []).includes(key);
    const showTrans = Boolean(state.writingShowSourceTrans);
    const showModel = Boolean(state.writingShowModel[task]);

    const sourceTransHtml =
      task === "summary" && showTrans && Array.isArray(spec.source_translations) && spec.source_translations.length
        ? `<div class="source-translation-box">
            <div style="font-weight:800;color:var(--primary);margin-bottom:6px;">🇯🇵 原文の日本語訳</div>
            ${spec.source_translations
              .map((tr, i) => `<p><strong>[第${i + 1}段落]</strong> ${escHtml(tr)}</p>`)
              .join("")}
          </div>`
        : "";

    const practiceModelHtml =
      state.session.mode === "practice"
        ? task === "summary"
          ? `<div style="margin-top:12px;">
              <button type="button" class="btn btn-xs btn-secondary" data-toggle-practice-model="summary">
                ${showModel ? "模範解答・要点を隠す" : "✨ 模範解答・要点を確認（練習モード）"}
              </button>
              ${
                showModel
                  ? `<div class="practice-model-box">
                      <strong>✨ 模範解答（${countWords(spec.model_answer || "")}語）</strong>
                      <p class="passage-para clickable-speech" data-speak-en="${escHtml(spec.model_answer || "")}" style="margin:6px 0;">${escHtml(spec.model_answer || "")}</p>
                      ${spec.model_answer_ja ? `<div style="font-size:0.84rem;color:var(--text-muted);">${escHtml(spec.model_answer_ja)}</div>` : ""}
                      ${
                        Array.isArray(spec.key_points) && spec.key_points.length
                          ? `<div style="margin-top:8px;font-size:0.83rem;">
                              <strong>3段落の要点：</strong>
                              <ul style="margin:4px 0 0;padding-left:18px;">
                                ${spec.key_points.map((kp) => `<li><strong>第${kp.paragraph || ""}段落：</strong>${escHtml(kp.point_ja || "")}</li>`).join("")}
                              </ul>
                            </div>`
                          : ""
                      }
                      ${renderVocabChips(spec.useful_expressions)}
                    </div>`
                  : ""
              }
            </div>`
          : `<div style="margin-top:12px;">
              <button type="button" class="btn btn-xs btn-secondary" data-toggle-practice-model="essay">
                ${showModel ? "模範解答（賛成・反対）を隠す" : "✨ 模範解答（賛成・反対）を確認（練習モード）"}
              </button>
              ${
                showModel
                  ? `<div class="practice-model-box">
                      <div style="margin-bottom:10px;">
                        <strong>👍 賛成・Agree 模範解答（${countWords(spec.model_answer_agree || "")}語）</strong>
                        <p class="passage-para clickable-speech" data-speak-en="${escHtml(spec.model_answer_agree || "")}" style="margin:6px 0;">${escHtml(spec.model_answer_agree || "")}</p>
                        ${spec.model_answer_agree_ja ? `<div style="font-size:0.82rem;color:var(--text-muted);">${escHtml(spec.model_answer_agree_ja)}</div>` : ""}
                      </div>
                      <div style="padding-top:10px;border-top:1px dashed var(--border);">
                        <strong>👎 反対・Disagree 模範解答（${countWords(spec.model_answer_disagree || "")}語）</strong>
                        <p class="passage-para clickable-speech" data-speak-en="${escHtml(spec.model_answer_disagree || "")}" style="margin:6px 0;">${escHtml(spec.model_answer_disagree || "")}</p>
                        ${spec.model_answer_disagree_ja ? `<div style="font-size:0.82rem;color:var(--text-muted);">${escHtml(spec.model_answer_disagree_ja)}</div>` : ""}
                      </div>
                      ${renderVocabChips(spec.useful_expressions)}
                    </div>`
                  : ""
              }
            </div>`
        : "";

    const leftCard =
      task === "summary"
        ? `<div class="writing-box-card">
            <div class="q-header">
              <span class="passage-label">${escHtml(spec.label || "大問4：英文要約")}</span>
              ${
                Array.isArray(spec.source_translations) && spec.source_translations.length
                  ? `<button type="button" class="btn btn-xs btn-secondary" data-toggle-source-trans="1">
                      ${showTrans ? "📄 日本語訳を隠す" : "📄 日本語訳を表示"}
                    </button>`
                  : ""
              }
            </div>
            <p style="font-size:0.9rem;color:var(--text-muted);margin:6px 0 12px;">${escHtml(spec.instruction_ja || `次の英文を読み、その内容をできる限り自分の言葉を使って英語で要約しなさい。語数の目安は${minW}〜${maxW}語です。`)}</p>
            ${(spec.source_paragraphs || []).map((p, i) => `<p class="passage-para"><strong>[第${i + 1}段落]</strong> ${escHtml(p)}</p>`).join("")}
            ${sourceTransHtml}
            ${practiceModelHtml}
          </div>`
        : `<div class="writing-box-card">
            <span class="passage-label">${escHtml(spec.label || "大問5：意見論述（エッセイ）")}</span>
            <p style="font-size:0.9rem;color:var(--text-muted);margin:6px 0 12px;">${escHtml(spec.instruction_ja || `与えられたTOPICについてエッセイを書きなさい。以下のPOINTSのうち2つを使って理由を述べ、序論・本論・結論の構成でまとめなさい。語数の目安は${minW}〜${maxW}語です。`)}</p>
            <div style="background:var(--bg-subtle);padding:16px;border-radius:10px;border-left:4px solid var(--primary);margin-bottom:14px;">
              <div style="font-size:0.78rem;font-weight:800;color:var(--text-muted);">TOPIC</div>
              <div style="font-family:var(--font-en);font-size:1.08rem;font-weight:800;margin-top:4px;">${escHtml(spec.topic || "")}</div>
              ${state.session.mode === "practice" && spec.topic_ja ? `<div style="font-size:0.85rem;color:var(--text-muted);margin-top:6px;">（訳）${escHtml(spec.topic_ja)}</div>` : ""}
            </div>
            <div id="essay-points-live">
              ${renderEssayPointsChipsHtml(spec.points || [], text, state.liveWritingFeedback.essay && (state.liveWritingFeedback.essay.points_used || state.liveWritingFeedback.essay.matched_points))}
            </div>
            ${practiceModelHtml}
          </div>`;

    body.innerHTML = `
      <div class="writing-layout" id="qcard-${key}">
        ${leftCard}
        <div class="writing-box-card">
          <div class="q-header">
            <span class="q-num-pill">✏️ あなたの解答（目安：${minW}〜${maxW}語）</span>
            <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${key}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
          </div>
          <textarea
            class="writing-textarea"
            id="writing-input-${task}"
            spellcheck="${state.session.mode === "practice" ? "true" : "false"}"
            placeholder="${
              task === "summary"
                ? `Write your ${minW}-${maxW} word summary in your own words (cover all 3 paragraphs without verbatim copying)...`
                : `Write your ${minW}-${maxW} word essay (4 paragraphs: Intro -> Body 1 -> Body 2 -> Conclusion using 2 of the 4 POINTS)...`
            }"
          >${escHtml(text)}</textarea>

          <div class="word-counter-bar" id="wc-bar-${task}"></div>

          <div style="margin-top:12px;display:flex;gap:10px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="btn btn-primary" id="live-check-writing-btn" data-task="${task}">
              🤖 AI基準で今すぐチェック（語数・構成・ルーブリック診断）
            </button>
            <button type="button" class="btn btn-secondary btn-sm" id="speak-draft-btn" data-task="${task}">
              🔊 自分の英文を音読確認
            </button>
          </div>

          <div class="writing-feedback-box" id="writing-feedback-${task}">
            ${renderWritingFeedbackHtml(state.liveWritingFeedback[task])}
          </div>
        </div>
      </div>`;

    updateWordCounterUI(task, minW, maxW);

    const ta = $(`#writing-input-${task}`);
    if (ta) {
      ta.addEventListener("input", () => {
        state.session.writing[task] = ta.value;
        state.dirty = true;
        updateWordCounterUI(task, minW, maxW);
        if (task === "essay") updateEssayPointsUI(spec);
        updateExamProgressIndicators();
      });
    }

    const checkBtn = $("#live-check-writing-btn");
    if (checkBtn) {
      checkBtn.addEventListener("click", () => runLiveWritingCheck(task));
    }

    const speakBtn = $("#speak-draft-btn");
    if (speakBtn) {
      speakBtn.addEventListener("click", () => {
        const draft = state.session.writing[task] || "";
        if (!draft.trim()) {
          showToast("先に英文を入力してください", "warn");
          return;
        }
        AudioEngine.speakText(draft, { lang: "en", label: "自分の英作文を音読" });
      });
    }
  }

  function updateWordCounterUI(task, minW, maxW) {
    const bar = $(`#wc-bar-${task}`);
    if (!bar) return;
    const wc = countWords(state.session.writing[task] || "");
    const closeMargin = task === "summary" ? 10 : 15;
    let cls = "ok";
    let statusText = `ちょうど良い語数です！（${minW}〜${maxW}語）`;
    let fillCls = "emerald";
    if (wc === 0) {
      cls = "warn";
      statusText = "未入力";
      fillCls = "primary";
    } else if (wc < minW - closeMargin || wc > maxW + closeMargin) {
      cls = "bad";
      statusText = wc < minW ? `語数不足（あと ${minW - wc}語 必要）` : `語数オーバー（+${wc - maxW}語）`;
      fillCls = "danger";
    } else if (wc < minW || wc > maxW) {
      cls = "warn";
      statusText = wc < minW ? `もう少し（あと ${minW - wc}語）` : `やや長い（+${wc - maxW}語）`;
      fillCls = "amber";
    }
    const pct = Math.min(100, Math.round((wc / maxW) * 100));
    bar.innerHTML = `
      <div class="wc-top">
        <span>現在の語数：<strong>${wc} 語</strong>（目安 ${minW}〜${maxW} 語）</span>
        <span class="wc-badge ${cls}">${statusText}</span>
      </div>
      <div class="progress-track">
        <div class="progress-fill ${fillCls}" style="width:${pct}%"></div>
      </div>`;
  }

  async function runLiveWritingCheck(task) {
    if (!state.activeExam) return;
    const text = state.session.writing[task] || "";
    const btn = $("#live-check-writing-btn");
    if (btn) {
      btn.disabled = true;
      btn.textContent = "⏳ 診断中...";
    }
    try {
      const res = await apiJson("/api/grade-writing", {
        method: "POST",
        body: JSON.stringify({
          exam_id: state.activeExam.exam_id,
          task,
          text,
        }),
      });
      state.liveWritingFeedback[task] = res.analysis || res;
      const box = $(`#writing-feedback-${task}`);
      if (box) box.innerHTML = renderWritingFeedbackHtml(state.liveWritingFeedback[task]);
      if (task === "essay" && state.activeExam.writing && state.activeExam.writing.essay) {
        updateEssayPointsUI(state.activeExam.writing.essay);
      }
      showToast("英作文のAI基準診断が完了しました", "success", 2200);
    } catch (err) {
      showToast(`診断エラー: ${err.message}`, "error");
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = "🤖 AI基準で今すぐチェック（語数・構成・ルーブリック診断）";
      }
    }
  }

  function renderWritingFeedbackHtml(fb) {
    if (!fb) return `<p style="font-size:0.84rem;color:var(--text-subtle);margin:0;">「AI基準で今すぐチェック」を押すと、4観点ライティングルーブリック・語数・構成・パラフレーズ診断が表示されます。</p>`;
    const r = fb.effective_rubric || fb.estimated_rubric || { content: 0, structure: 0, vocabulary: 0, grammar: 0, total: 0, max: 16 };
    let coverageHtml = "";

    if (fb.task === "summary") {
      const copyPct = Number(fb.copy_ratio_pct ?? 0);
      const copied = Array.isArray(fb.copied_chunks) ? fb.copied_chunks : [];
      const copyCls = copyPct >= 35 || copied.length >= 2 ? "danger" : copyPct >= 20 || copied.length > 0 ? "warn" : "";
      const copyWarnHtml = `
        <div class="copy-warning-banner ${copyCls}">
          ${
            copied.length > 0 || copyPct >= 20
              ? `⚠️ <strong>コピペ・丸写し注意（本文一致率 ${copyPct}%）：</strong> ${
                  copied.length ? `5語以上の連続一致を検出: ${copied.map((c) => `"${escHtml(c)}"`).join(", ")}。` : ""
                }自分の言葉（類義語・品詞変換）で言い換えると語彙・内容スコアが大きく伸びます。`
              : `✅ <strong>パラフレーズ良好（本文一致率 ${copyPct}%）：</strong> 5語以上の丸写しは検出されませんでした！`
          }
        </div>`;

      coverageHtml = `
        <div style="margin:10px 0;">
          ${
            Array.isArray(fb.key_point_coverage)
              ? `<strong style="font-size:0.84rem;">3段落の要点カバー状況（${fb.covered_points || 0}/${fb.total_points || 3}）</strong>
                 <div class="vocab-chips">
                   ${fb.key_point_coverage
                     .map(
                       (kp) =>
                         `<span class="status-badge ${kp.covered ? "completed" : "fail"}">${kp.covered ? "✅" : "⚠️"} 第${kp.index || kp.paragraph || ""}段落: ${escHtml(kp.point_ja || "")}</span>`
                     )
                     .join("")}
                 </div>`
              : ""
          }
          ${copyWarnHtml}
        </div>`;
    } else if (fb.task === "essay") {
      const ptsUsedCount = fb.points_used_count ?? (Array.isArray(fb.points_used) ? fb.points_used.length : null);
      const paraCount = fb.paragraph_count ?? null;
      coverageHtml = `
        <div class="vocab-chips" style="margin:10px 0;">
          <span class="status-badge ${fb.has_stance ? "completed" : "fail"}">${fb.has_stance ? "✅" : "⚠️"} 立場表明</span>
          <span class="status-badge ${fb.has_reason1 ? "completed" : "fail"}">${fb.has_reason1 ? "✅" : "⚠️"} 理由1</span>
          <span class="status-badge ${fb.has_reason2 ? "completed" : "fail"}">${fb.has_reason2 ? "✅" : "⚠️"} 理由2</span>
          <span class="status-badge ${fb.has_conclusion ? "completed" : "fail"}">${fb.has_conclusion ? "✅" : "⚠️"} 結論</span>
          ${
            ptsUsedCount != null
              ? `<span class="status-badge ${ptsUsedCount >= 2 ? "completed" : "fail"}">${ptsUsedCount >= 2 ? "✅" : "⚠️"} POINTS使用: ${ptsUsedCount}/4（目標2+）</span>`
              : ""
          }
          ${
            paraCount != null
              ? `<span class="status-badge ${paraCount >= 4 ? "completed" : "in_progress"}">段落数: ${paraCount}（推奨4段落）</span>`
              : ""
          }
        </div>`;
    }

    return `
      <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
        <strong>📊 4観点ライティングルーブリック推定</strong>
        <span class="status-badge completed">推定スコア: ${r.total} / ${r.max || 16} 点</span>
      </div>
      <div class="rubric-grid">
        <div class="rubric-cell"><div class="r-label">内容</div><div class="r-score">${r.content}/4</div></div>
        <div class="rubric-cell"><div class="r-label">構成</div><div class="r-score">${r.structure}/4</div></div>
        <div class="rubric-cell"><div class="r-label">語彙</div><div class="r-score">${r.vocabulary}/4</div></div>
        <div class="rubric-cell"><div class="r-label">文法</div><div class="r-score">${r.grammar}/4</div></div>
      </div>
      ${coverageHtml}
      ${
        (fb.strengths || []).length
          ? `<div style="margin-top:8px;font-size:0.86rem;">
              <strong style="color:var(--emerald);">👍 良い点</strong>
              <ul style="margin:4px 0 0;padding-left:20px;">${fb.strengths.map((s) => `<li>${escHtml(s)}</li>`).join("")}</ul>
            </div>`
          : ""
      }
      ${
        (fb.improvements || []).length
          ? `<div style="margin-top:8px;font-size:0.86rem;">
              <strong style="color:var(--accent-hover);">💡 さらに伸ばすポイント</strong>
              <ul style="margin:4px 0 0;padding-left:20px;">${fb.improvements.map((s) => `<li>${escHtml(s)}</li>`).join("")}</ul>
            </div>`
          : ""
      }`;
  }

  // --------------------------------------------------------------------------
  // Listening Section (3 Parts: Part 1 Dialogues 1-12, Part 2 Passages A-F 13-24, Part 3 Real-Life 25-29)
  // --------------------------------------------------------------------------
  function updateRealLifePreReadUI() {
    const active = state.realLifePreRead || { number: null, remaining: 0 };
    $$("[data-preread-bar]").forEach((bar) => {
      const num = Number(bar.dataset.prereadBar);
      if (active.number === num && active.remaining > 0) {
        bar.classList.remove("hidden");
        const span = bar.querySelector(".preread-text");
        if (span) {
          span.textContent = `📖 状況・質問の先読みタイム：残り ${active.remaining} 秒（終了後に放送音声が自動再生されます）`;
        }
      } else {
        bar.classList.add("hidden");
      }
    });
  }

  function renderListeningSection(body, part) {
    const ex = state.activeExam;
    const bset = new Set(state.session.bookmarks || []);

    const partHeading =
      part === 1
        ? "第1部（No.1〜12 対話文＋質問・4択）"
        : part === 2
        ? "第2部（No.13〜24 パッセージ A〜F × 各2問）"
        : "第3部（No.25〜29 Real-Life形式：状況・質問先読み＋放送音声）";

    const studioBarHtml = `
      <div class="listening-studio-bar">
        <div class="ls-row">
          <div>
            <strong>🎧 リスニング ${partHeading}</strong>
            <div style="font-size:0.82rem;color:var(--text-muted);">
              ${state.ttsStatus.neural_available ? "✨ AIニューラル音声（男女別話者＋ナレーター・先読みプリフェッチ対応）有効" : "🔊 ブラウザ標準ネイティブ英語音声（男女自動切替）で再生"}
            </div>
          </div>
          <div class="ls-controls">
            <button type="button" class="btn btn-sm ${state.fullPlayActive ? "btn-danger" : "btn-accent"}" id="btn-full-listening-play">
              ${state.fullPlayActive ? "⏹ 連続再生を停止" : `▶ 第${part}部 通し再生`}
            </button>
            <button type="button" class="btn btn-sm btn-primary" id="btn-full-all-play" title="Part 1 (1-12) → Part 2 (A-F, 13-24) → Part 3 (Real-Life 25-29) を本番同様に連続再生">
              ▶ 本番リスニング連続再生（全29問）
            </button>
            ${
              state.ttsStatus.neural_available
                ? `<button type="button" class="btn btn-sm btn-secondary" id="btn-warmup-listening" title="この模試のリスニング全3部（23ユニット・29問）を並列キャッシュして待ち時間ゼロで再生">
                    ⚡ 全29問を事前準備
                  </button>`
                : ""
            }
            <select id="listening-speed-select" class="select-sm" aria-label="再生速度">
              ${[0.75, 0.85, 1.0, 1.15, 1.25]
                .map((s) => `<option value="${s}" ${Math.abs(state.listeningSpeed - s) < 0.01 ? "selected" : ""}>速度 ${s.toFixed(2).replace(/\.00$/, ".0")}x</option>`)
                .join("")}
            </select>
            <button type="button" class="btn btn-sm btn-secondary redistribution-only" id="btn-download-full-mp3" title="edge-tts導入時に全29問のリスニングMP3を保存">
              ⬇ 全29問MP3保存
            </button>
          </div>
        </div>
        <div id="full-play-banner" class="now-playing-banner ${state.fullPlayActive ? "" : "hidden"}">
          <span id="full-play-status-text">${escHtml(state.fullPlayNowText || "再生中...")}</span>
          <button type="button" class="btn btn-xs btn-outline-light" id="btn-stop-full-banner">■ 停止</button>
        </div>
      </div>`;

    let cardsHtml = "";
    let prefetchSpecs = [];

    if (part === 1) {
      const items = getListeningPart1(ex);
      prefetchSpecs = items.slice(0, 2).map((it) => ({ part: 1, number: it.number }));
      cardsHtml = items
        .map((item) => {
          const key = `L${item.number}`;
          const sel = Number(state.session.listening[String(item.number)] || 0);
          const flagged = bset.has(key);
          const played = Boolean(state.listeningPlayedOnce[key]);
          const examLock = state.session.mode === "exam" && played;
          const showScript = Boolean(state.listeningShowScripts[key]);

          const scriptHtml = showScript
            ? `<div class="script-reveal-box">
                ${(item.dialogue || [])
                  .map((t) => {
                    const sp = normalizeSpeaker(t.speaker);
                    return `<div class="dialogue-line">
                      <span class="speaker-badge ${sp.code}">${escHtml(sp.label)}</span>
                      <div>
                        <div style="font-family:var(--font-en);">${escHtml(t.text)}</div>
                        ${t.ja ? `<div style="font-size:0.82rem;color:var(--text-muted);">${escHtml(t.ja)}</div>` : ""}
                      </div>
                    </div>`;
                  })
                  .join("")}
                <div style="margin-top:8px;padding-top:8px;border-top:1px dashed var(--border);">
                  <strong>Question:</strong> <span style="font-family:var(--font-en);">${escHtml(item.question || "")}</span>
                  ${item.question_ja ? `<div style="font-size:0.82rem;color:var(--text-muted);">${escHtml(item.question_ja)}</div>` : ""}
                </div>
              </div>`
            : "";

          return `
            <article class="question-card" id="qcard-${key}">
              <div class="q-header">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span class="q-num-pill">No.${item.number}</span>
                  <button type="button" class="btn btn-sm btn-primary" data-play-listening="${item.number}" data-part="1" ${examLock ? "disabled" : ""}>
                    ${examLock ? "✓ 再生済（本番1回限り）" : "▶ 音声を再生"}
                  </button>
                  ${
                    state.session.mode === "practice"
                      ? `<button type="button" class="btn btn-xs btn-secondary" data-toggle-script="${key}">${showScript ? "スクリプト・和訳を隠す" : "📄 スクリプト・和訳表示"}</button>`
                      : ""
                  }
                  <button type="button" class="btn btn-xs btn-ghost redistribution-only" data-dl-listening="${item.number}" data-part="1" title="この1問のMP3を保存">⬇ MP3</button>
                </div>
                <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${key}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
              </div>
              <div class="choices-grid single-col">
                ${(item.choices || [])
                  .map((ch, idx) => {
                    const num = idx + 1;
                    let cls = sel === num ? "selected" : "";
                    if (state.session.mode === "practice" && sel) {
                      if (num === item.answer) cls += " correct";
                      else if (num === sel && sel !== item.answer) cls += " wrong";
                    }
                    return `<button type="button" class="choice-btn ${cls}" data-ans-type="listening" data-qnum="${item.number}" data-choice="${num}">
                      <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                    </button>`;
                  })
                  .join("")}
              </div>
              ${scriptHtml}
              ${
                state.session.mode === "practice" && sel
                  ? `<div class="explanation-box">
                      <strong>${sel === item.answer ? "✅ 正解！" : `❌ 正解: ${item.answer}`}</strong>
                      <div style="margin-top:4px;">${escHtml(item.explanation || "")}</div>
                      ${renderVocabChips(item.key_vocab)}
                    </div>`
                  : ""
              }
            </article>`;
        })
        .join("");
    } else if (part === 2) {
      const passages = getListeningPart2Passages(ex);
      prefetchSpecs = passages.slice(0, 2).map((psg) => ({
        part: 2,
        label: psg.label,
        number: Number((psg.questions[0] && psg.questions[0].number) || 13),
      }));

      cardsHtml = `
        <div class="section-intro-banner">
          <strong>🎧 リスニング第2部（Passages A〜F・全12問）：</strong> 各パッセージ（約120〜155語の解説・講義）が<strong>1回だけ</strong>放送され、その後に<strong>2つの質問</strong>が続きます。各パッセージカードの再生ボタンで「本文＋2問の質問」を続けて聴けます。
        </div>
        ${passages
          .map((psg) => {
            const qs = psg.questions || [];
            const firstNum = qs[0] ? qs[0].number : "";
            const lastNum = qs.length > 1 ? qs[qs.length - 1].number : firstNum;
            const rangeText = firstNum && lastNum && firstNum !== lastNum ? `No. ${firstNum}–${lastNum}` : `No. ${firstNum}`;
            const psgKey = `LP-${psg.label}`;
            const played = Boolean(state.listeningPlayedOnce[psgKey]);
            const examLock = state.session.mode === "exam" && played;
            const showScript = Boolean(state.listeningShowScripts[psgKey]);
            const genderLabel = normalizeGender(psg.speaker_gender) === "M" ? "男性話者" : "女性話者";

            const scriptHtml = showScript
              ? `<div class="script-reveal-box" style="margin-bottom:14px;">
                  <div style="font-weight:800;margin-bottom:6px;color:var(--primary);">📖 ${escHtml(psg.title || `Passage ${psg.label}`)}</div>
                  <div style="font-family:var(--font-en);line-height:1.75;margin-bottom:8px;">${escHtml(psg.passage || "")}</div>
                  ${psg.passage_ja ? `<div style="font-size:0.84rem;color:var(--text-muted);padding-top:8px;border-top:1px dashed var(--border);">${escHtml(psg.passage_ja)}</div>` : ""}
                </div>`
              : "";

            const subQsHtml = qs
              .map((q) => {
                const qKey = `L${q.number}`;
                const sel = Number(state.session.listening[String(q.number)] || 0);
                const flagged = bset.has(qKey);
                return `
                  <div class="passage-subquestion" id="qcard-${qKey}">
                    <div class="q-header">
                      <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
                        <span class="q-num-pill">No.${q.number}</span>
                        ${
                          state.session.mode === "practice"
                            ? `<button type="button" class="btn btn-xs btn-secondary" data-play-p2q="${q.number}" title="この質問文のみを再生">🔊 質問再生</button>`
                            : ""
                        }
                      </div>
                      <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${qKey}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
                    </div>
                    ${
                      showScript
                        ? `<div style="margin-bottom:10px;padding:8px 10px;border-radius:8px;background:var(--bg-subtle);font-size:0.85rem;">
                            <strong>Q:</strong> <span style="font-family:var(--font-en);">${escHtml(q.question || "")}</span>
                            ${q.question_ja ? `<div style="font-size:0.8rem;color:var(--text-muted);margin-top:2px;">${escHtml(q.question_ja)}</div>` : ""}
                          </div>`
                        : ""
                    }
                    <div class="choices-grid single-col">
                      ${(q.choices || [])
                        .map((ch, idx) => {
                          const num = idx + 1;
                          let cls = sel === num ? "selected" : "";
                          if (state.session.mode === "practice" && sel) {
                            if (num === q.answer) cls += " correct";
                            else if (num === sel && sel !== q.answer) cls += " wrong";
                          }
                          return `<button type="button" class="choice-btn ${cls}" data-ans-type="listening" data-qnum="${q.number}" data-choice="${num}">
                            <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                          </button>`;
                        })
                        .join("")}
                    </div>
                    ${
                      state.session.mode === "practice" && sel
                        ? `<div class="explanation-box">
                            <strong>${sel === q.answer ? "✅ 正解！" : `❌ 正解: ${q.answer}`}</strong>
                            <div style="margin-top:4px;">${escHtml(q.explanation || "")}</div>
                            ${renderVocabChips(q.key_vocab)}
                          </div>`
                        : ""
                    }
                  </div>`;
              })
              .join("");

            return `
              <section class="listening-passage-card" id="qcard-${psgKey}">
                <div class="passage-card-head">
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span class="passage-label" style="margin:0;">Passage ${escHtml(psg.label)} (${rangeText})</span>
                    <span class="tag-chip">🎙️ ${genderLabel}</span>
                    ${state.session.mode === "practice" && psg.title ? `<span class="tag-chip accent">${escHtml(psg.title)}</span>` : ""}
                  </div>
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <button type="button" class="btn btn-sm btn-primary" data-play-passage="${escHtml(psg.label)}" ${examLock ? "disabled" : ""}>
                      ${examLock ? "✓ 再生済（本番1回限り）" : `▶ Passage ${escHtml(psg.label)} を再生（本文＋2問）`}
                    </button>
                    ${
                      state.session.mode === "practice"
                        ? `<button type="button" class="btn btn-xs btn-secondary" data-toggle-script="${psgKey}">${showScript ? "原稿・和訳を隠す" : "📄 原稿・和訳表示"}</button>`
                        : ""
                    }
                    <button type="button" class="btn btn-xs btn-ghost redistribution-only" data-dl-passage="${escHtml(psg.label)}" title="このパッセージのMP3を保存">⬇ MP3</button>
                  </div>
                </div>
                ${scriptHtml}
                <div class="passage-subquestions-grid">
                  ${subQsHtml}
                </div>
              </section>`;
          })
          .join("")}`;
    } else {
      // Part 3: Real-Life (No. 25–29)
      const items = getListeningPart3(ex);
      prefetchSpecs = items.slice(0, 2).map((it) => ({ part: 3, number: it.number }));

      cardsHtml = `
        <div class="section-intro-banner">
          <strong>🎧 リスニング第3部（Real-Life形式・No.25〜29）：</strong> まず印刷された<strong>Situation（状況）</strong>と<strong>Question（質問）</strong>を<strong>10秒間で先読み</strong>してから、放送されるアナウンス／留守番電話を聴いて最も適切な選択肢を選びなさい。
        </div>
        ${items
          .map((item) => {
            const key = `L${item.number}`;
            const sel = Number(state.session.listening[String(item.number)] || 0);
            const flagged = bset.has(key);
            const played = Boolean(state.listeningPlayedOnce[key]);
            const examLock = state.session.mode === "exam" && played;
            const showScript = Boolean(state.listeningShowScripts[key]);
            const preActive = state.realLifePreRead && state.realLifePreRead.number === item.number && state.realLifePreRead.remaining > 0;

            const scriptHtml = showScript
              ? `<div class="script-reveal-box">
                  <div style="font-weight:800;color:var(--primary);margin-bottom:6px;">📢 放送音声スクリプト（Announcement）</div>
                  <div style="font-family:var(--font-en);line-height:1.75;margin-bottom:8px;">${escHtml(item.announcement || "")}</div>
                  ${item.announcement_ja ? `<div style="font-size:0.84rem;color:var(--text-muted);padding-top:8px;border-top:1px dashed var(--border);">${escHtml(item.announcement_ja)}</div>` : ""}
                </div>`
              : "";

            return `
              <article class="question-card reallife-card" id="qcard-${key}">
                <div class="q-header">
                  <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                    <span class="q-num-pill">No.${item.number} <span class="tag-chip accent">Real-Life</span></span>
                    <button type="button" class="btn btn-sm btn-accent" data-start-preread="${item.number}" ${examLock ? "disabled" : ""} title="10秒間の先読みカウントダウン後に自動で放送音声を再生します">
                      ⏱️ 10秒先読み→放送再生
                    </button>
                    <button type="button" class="btn btn-sm btn-primary" data-play-listening="${item.number}" data-part="3" ${examLock ? "disabled" : ""}>
                      ${examLock ? "✓ 再生済（本番1回限り）" : "▶ 放送音声を今すぐ再生"}
                    </button>
                    ${
                      state.session.mode === "practice"
                        ? `<button type="button" class="btn btn-xs btn-secondary" data-toggle-script="${key}">${showScript ? "放送原稿・和訳を隠す" : "📄 放送原稿・和訳表示"}</button>`
                        : ""
                    }
                    <button type="button" class="btn btn-xs btn-ghost redistribution-only" data-dl-listening="${item.number}" data-part="3" title="この問題のMP3を保存">⬇ MP3</button>
                  </div>
                  <button type="button" class="bookmark-btn ${flagged ? "active" : ""}" data-bookmark="${key}">${flagged ? "🚩 見直し中" : "🏳️ 後で見直す"}</button>
                </div>

                <div class="reallife-preread-bar ${preActive ? "" : "hidden"}" data-preread-bar="${item.number}">
                  <span class="preread-text">📖 状況・質問の先読みタイム：残り ${preActive ? state.realLifePreRead.remaining : 10} 秒</span>
                </div>

                <div class="reallife-brief-grid">
                  <div class="reallife-situation-box">
                    <div class="reallife-box-label">📋 Situation（状況）</div>
                    <div class="reallife-box-text">${escHtml(item.situation || "")}</div>
                    ${showScript && item.situation_ja ? `<div class="reallife-box-ja">${escHtml(item.situation_ja)}</div>` : ""}
                  </div>
                  <div class="reallife-question-box">
                    <div class="reallife-box-label">❓ Question（質問）</div>
                    <div class="reallife-box-text">${escHtml(item.question || "")}</div>
                    ${showScript && item.question_ja ? `<div class="reallife-box-ja">${escHtml(item.question_ja)}</div>` : ""}
                  </div>
                </div>

                <div class="choices-grid single-col">
                  ${(item.choices || [])
                    .map((ch, idx) => {
                      const num = idx + 1;
                      let cls = sel === num ? "selected" : "";
                      if (state.session.mode === "practice" && sel) {
                        if (num === item.answer) cls += " correct";
                        else if (num === sel && sel !== item.answer) cls += " wrong";
                      }
                      return `<button type="button" class="choice-btn ${cls}" data-ans-type="listening" data-qnum="${item.number}" data-choice="${num}">
                        <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                      </button>`;
                    })
                    .join("")}
                </div>
                ${scriptHtml}
                ${
                  state.session.mode === "practice" && sel
                    ? `<div class="explanation-box">
                        <strong>${sel === item.answer ? "✅ 正解！" : `❌ 正解: ${item.answer}`}</strong>
                        <div style="margin-top:4px;">${escHtml(item.explanation || "")}</div>
                        ${renderVocabChips(item.key_vocab)}
                      </div>`
                    : ""
                }
              </article>`;
          })
          .join("")}`;
    }

    body.innerHTML = studioBarHtml + cardsHtml;

    // Automatically prefetch first 2 audio units of this part in the background
    if (AudioEngine.useNeural() && prefetchSpecs.length) {
      AudioEngine.prefetchListeningItems(ex.exam_id, prefetchSpecs);
    }

    // Bind Listening Controls
    const speedSel = $("#listening-speed-select");
    if (speedSel) {
      speedSel.onchange = () => {
        state.listeningSpeed = parseFloat(speedSel.value) || 1.0;
        if (AudioEngine.currentAudio) {
          AudioEngine.currentAudio.playbackRate = Math.max(0.5, Math.min(2.0, state.listeningSpeed));
        }
      };
    }

    const warmBtn = $("#btn-warmup-listening");
    if (warmBtn) {
      warmBtn.onclick = async () => {
        if (warmBtn.disabled) return;
        warmBtn.disabled = true;
        const res = await AudioEngine.warmUpExamListening(ex, (done, total) => {
          warmBtn.textContent = `⚡ 準備中... ${done}/${total}`;
        });
        warmBtn.disabled = false;
        if (res.ok === res.total && res.total > 0) {
          warmBtn.textContent = `✅ 全${res.total}ユニット準備完了`;
          showToast(`リスニング全29問（${res.total}音声ユニット）をキャッシュしました！待ち時間ゼロで再生できます。`, "success", 4000);
        } else {
          warmBtn.textContent = `⚡ 事前準備 (${res.ok}/${res.total})`;
          showToast(`音声事前準備: ${res.ok}/${res.total}完了（通信が不安定な場合はブラウザ音声へ自動切替されます）`, "warn", 4500);
        }
      };
    }

    const fullBtn = $("#btn-full-listening-play");
    if (fullBtn) {
      fullBtn.onclick = () => {
        if (state.fullPlayActive) AudioEngine.stop();
        else startFullListeningPlayback([part]);
      };
    }

    const fullAllBtn = $("#btn-full-all-play");
    if (fullAllBtn) {
      fullAllBtn.onclick = () => {
        if (state.fullPlayActive) AudioEngine.stop();
        else startFullListeningPlayback([1, 2, 3]);
      };
    }

    const stopBannerBtn = $("#btn-stop-full-banner");
    if (stopBannerBtn) stopBannerBtn.onclick = () => AudioEngine.stop();

    const dlFullBtn = $("#btn-download-full-mp3");
    if (dlFullBtn) {
      dlFullBtn.onclick = () => {
        if (isProtectedMode()) {
          showToast("配布保護モードでは音声ファイルのダウンロードは無効化されています。", "warn", 3800);
          return;
        }
        if (!state.ttsStatus.neural_available) {
          showToast("全29問MP3生成にはAIニューラル音声パック（setup_neural_voice）の導入が必要です", "warn", 4500);
          return;
        }
        showToast("全29問リスニングMP3を並列高速生成しています（完了後に自動ダウンロードされます）...", "info", 4500);
        window.location.href = `/api/tts/listening-full/${encodeURIComponent(ex.exam_id)}?rate=${state.listeningSpeed}&pause=10&download=1`;
      };
    }
  }

  function updateFullPlayBanner() {
    const banner = $("#full-play-banner");
    const txt = $("#full-play-status-text");
    const btn = $("#btn-full-listening-play");
    if (banner) banner.classList.toggle("hidden", !state.fullPlayActive);
    if (txt) txt.textContent = state.fullPlayNowText || "再生中...";
    if (btn) {
      const part =
        state.session.current_section === "listening_part3"
          ? 3
          : state.session.current_section === "listening_part2"
          ? 2
          : 1;
      btn.textContent = state.fullPlayActive ? "⏹ 連続再生を停止" : `▶ 第${part}部 通し再生`;
      btn.className = `btn btn-sm ${state.fullPlayActive ? "btn-danger" : "btn-accent"}`;
    }
  }

  async function startFullListeningPlayback(partsList) {
    if (!state.activeExam) return;
    AudioEngine.stop();
    state.fullPlayActive = true;
    state.fullPlayAbort = false;
    const ex = state.activeExam;

    if (state.session.timer.active_phase !== "listening") {
      state.session.timer.active_phase = "listening";
      updateTimerDisplay();
    }
    if (!state.timerRunning) startExamTimer();

    for (const part of partsList) {
      if (state.fullPlayAbort) break;
      const targetSec = part === 3 ? "listening_part3" : part === 2 ? "listening_part2" : "listening_part1";
      if (state.session.current_section !== targetSec) {
        state.session.current_section = targetSec;
        renderExamRoom();
      }

      if (part === 1) {
        const items = getListeningPart1(ex);
        for (const item of items) {
          if (state.fullPlayAbort) break;
          const key = `L${item.number}`;
          state.fullPlayNowText = `🎧 再生中：第1部 No.${item.number}（対話文を聴いて解答してください）`;
          updateFullPlayBanner();

          const card = $(`#qcard-${key}`);
          if (card) {
            $$(".highlighted-jump").forEach((c) => c.classList.remove("highlighted-jump"));
            card.classList.add("highlighted-jump");
            card.scrollIntoView({ behavior: "smooth", block: "center" });
          }

          const ok = await AudioEngine.playListeningItem(ex.exam_id, 1, item, {
            pauseSeconds: 10,
            rate: state.listeningSpeed,
            fromFullMode: true,
            onPauseTick: (rem) => {
              state.fullPlayNowText = `⏳ 第1部 No.${item.number} 解答タイム：残り ${rem} 秒`;
              updateFullPlayBanner();
            },
          });
          state.listeningPlayedOnce[key] = true;
          if (!ok || state.fullPlayAbort) break;
        }
      } else if (part === 2) {
        const passages = getListeningPart2Passages(ex);
        for (const psg of passages) {
          if (state.fullPlayAbort) break;
          const psgKey = `LP-${psg.label}`;
          const qs = psg.questions || [];
          const firstNum = qs[0] ? qs[0].number : "";
          const lastNum = qs.length > 1 ? qs[qs.length - 1].number : firstNum;
          state.fullPlayNowText = `🎧 再生中：第2部 Passage ${psg.label} (No.${firstNum}–${lastNum}) — 本文＋2問を聴いて解答してください`;
          updateFullPlayBanner();

          const card = $(`#qcard-${psgKey}`);
          if (card) {
            $$(".highlighted-jump").forEach((c) => c.classList.remove("highlighted-jump"));
            card.classList.add("highlighted-jump");
            card.scrollIntoView({ behavior: "smooth", block: "center" });
          }

          const ok = await AudioEngine.playListeningItem(ex.exam_id, 2, psg, {
            pauseSeconds: 10,
            rate: state.listeningSpeed,
            fromFullMode: true,
            onPauseTick: (rem, qn) => {
              state.fullPlayNowText = `⏳ Passage ${psg.label} ${qn ? `No.${qn}` : `No.${firstNum}–${lastNum}`} 解答タイム：残り ${rem} 秒`;
              updateFullPlayBanner();
            },
          });
          state.listeningPlayedOnce[psgKey] = true;
          if (!ok || state.fullPlayAbort) break;
        }
      } else if (part === 3) {
        const items = getListeningPart3(ex);
        for (const item of items) {
          if (state.fullPlayAbort) break;
          const key = `L${item.number}`;
          state.fullPlayNowText = `📖 第3部 Real-Life No.${item.number}：状況と質問を10秒間で先読みしてください...`;
          updateFullPlayBanner();

          const card = $(`#qcard-${key}`);
          if (card) {
            $$(".highlighted-jump").forEach((c) => c.classList.remove("highlighted-jump"));
            card.classList.add("highlighted-jump");
            card.scrollIntoView({ behavior: "smooth", block: "center" });
          }

          const ok = await AudioEngine.playListeningItem(ex.exam_id, 3, item, {
            preReadSeconds: 10,
            pauseSeconds: 10,
            rate: state.listeningSpeed,
            fromFullMode: true,
            onPreReadTick: (rem) => {
              state.fullPlayNowText = `📖 第3部 Real-Life No.${item.number} 先読みタイム：残り ${rem} 秒（Situation & Question を確認）`;
              updateFullPlayBanner();
            },
            onPauseTick: (rem) => {
              state.fullPlayNowText = `⏳ 第3部 Real-Life No.${item.number} 解答タイム：残り ${rem} 秒`;
              updateFullPlayBanner();
            },
          });
          state.listeningPlayedOnce[key] = true;
          if (!ok || state.fullPlayAbort) break;
        }
      }
    }

    if (!state.fullPlayAbort) {
      showToast("🎧 本番リスニング連続再生が完了しました！", "success", 4000);
    }
    state.fullPlayActive = false;
    AudioEngine.setPlayingUI(false);
    updateFullPlayBanner();
  }

  async function submitCurrentExam() {
    if (!state.activeExam) return;
    const { rAns, wAns, lAns } = countAnsweredStats();
    const unansweredR = READING_TOTAL - rAns;
    const unansweredL = LISTENING_TOTAL - lAns;
    const unansweredW = 2 - wAns;

    const ok = await openConfirm(
      "模試を採点して終了しますか？",
      `<p><strong>${escHtml(state.activeExam.title)}</strong> の解答を提出し、推定3技能換算スコアと詳細解説を表示します。</p>
       <ul style="margin:8px 0 0;padding-left:20px;font-size:0.9rem;">
         <li>リーディング：${rAns} / ${READING_TOTAL} 問回答済 ${unansweredR > 0 ? `<strong style="color:var(--accent-hover);">（未回答 ${unansweredR}問）</strong>` : "✅"}</li>
         <li>ライティング：${wAns} / 2 題入力済 ${unansweredW > 0 ? `<strong style="color:var(--accent-hover);">（未入力 ${unansweredW}題）</strong>` : "✅"}</li>
         <li>リスニング：${lAns} / ${LISTENING_TOTAL} 問回答済 ${unansweredL > 0 ? `<strong style="color:var(--accent-hover);">（未回答 ${unansweredL}問）</strong>` : "✅"}</li>
       </ul>`,
      "採点する"
    );
    if (!ok) return;

    AudioEngine.stop();
    stopExamTimer();

    try {
      const res = await apiJson("/api/grade", {
        method: "POST",
        body: JSON.stringify({
          exam_id: state.activeExam.exam_id,
          mode: state.session.mode,
          submission: {
            reading_answers: state.session.reading,
            listening_answers: state.session.listening,
            writing_summary: state.session.writing.summary,
            writing_essay: state.session.writing.essay,
            writing: {
              summary: state.session.writing.summary,
              essay: state.session.writing.essay,
            },
          },
          bookmarks: state.session.bookmarks,
        }),
      });

      const finishedId = state.activeExam.exam_id;
      state.reviewExamId = finishedId;
      state.reviewExamData = state.activeExam;
      state.reviewResult = res.result;
      state.activeExam = null;
      state.dirty = false;

      if (res.kpi) state.kpi = res.kpi;
      if (res.mistakes) state.mistakes = res.mistakes;
      await loadBootstrap();

      const sc = getScaledFromResult(res.result) || { total: 0, max_total: MAX_TOTAL_SCORE, pass_band: "", passed: false };
      showToast(
        `採点完了！ 推定3技能換算スコア: ${sc.total} / ${sc.max_total}（${sc.pass_band}）`,
        sc.passed ? "success" : "info",
        5000
      );
      switchView("review");
      renderReviewView();
    } catch (err) {
      showToast(`採点エラー: ${err.message}`, "error");
    }
  }

  // --------------------------------------------------------------------------
  // VIEW 3: RESULTS & DETAILED REVIEW
  // --------------------------------------------------------------------------
  async function openReviewForExam(examId) {
    state.reviewExamId = examId;
    switchView("review");
    await loadReviewExam(examId);
  }

  async function ensureReviewViewLoaded() {
    if (!state.reviewExamId && state.exams.length) {
      const completed = state.exams.find((e) => e.status === "completed");
      state.reviewExamId = (completed || state.exams[0]).exam_id;
    }
    if (state.reviewExamId) {
      const sel = $("#review-exam-select");
      if (sel) sel.value = state.reviewExamId;
      await loadReviewExam(state.reviewExamId);
    }
  }

  async function loadReviewExam(examId) {
    if (!examId) return;
    try {
      const data = await apiJson(`/api/exams/${encodeURIComponent(examId)}`);
      state.reviewExamId = examId;
      state.reviewExamData = data.exam;
      state.reviewResult = data.latest_result || null;
      if (state.reviewResult && state.reviewResult.writing) {
        const sr = state.reviewResult.writing.summary && state.reviewResult.writing.summary.effective_rubric;
        const er = state.reviewResult.writing.essay && state.reviewResult.writing.essay.effective_rubric;
        if (sr) state.reviewSelfScores.summary = { content: sr.content, structure: sr.structure, vocabulary: sr.vocabulary, grammar: sr.grammar };
        if (er) state.reviewSelfScores.essay = { content: er.content, structure: er.structure, vocabulary: er.vocabulary, grammar: er.grammar };
      }
      renderReviewView();
    } catch (err) {
      showToast(`解説データの読み込みに失敗しました: ${err.message}`, "error");
    }
  }

  function renderReviewView() {
    const scorePanel = $("#review-score-panel");
    const docxPanel = $("#review-docx-panel");
    const detailPanel = $("#review-detail-panel");
    const ex = state.reviewExamData;
    if (!ex) {
      scorePanel.innerHTML = `<div class="empty-state-card"><h3>表示する模試を選択してください</h3></div>`;
      docxPanel.innerHTML = "";
      detailPanel.innerHTML = "";
      return;
    }

    const res = state.reviewResult;
    const sc = getScaledFromResult(res);
    if (res && sc) {
      const verdictCls = sc.passed ? "pass" : sc.total >= BORDER_SCORE ? "border" : "retry";
      const rParts = (res.reading && res.reading.parts) || {};
      const lParts = (res.listening && res.listening.parts) || {};
      const cats = (res.reading && res.reading.categories) || [];

      const barRow = (label, correct, total) => {
        const pct = total > 0 ? Math.round((correct / total) * 100) : 0;
        const fill = pct >= 75 ? "emerald" : pct >= 55 ? "amber" : "danger";
        return `<div class="bar-chart-row">
          <span>${escHtml(label)}</span>
          <div class="progress-track"><div class="progress-fill ${fill}" style="width:${pct}%"></div></div>
          <strong>${correct}/${total} (${pct}%)</strong>
        </div>`;
      };

      scorePanel.innerHTML = `
        <div class="scaled-hero-card">
          <div class="scaled-gauge-box">
            <div style="font-size:0.8rem;font-weight:800;color:var(--text-muted);">推定 3技能換算スコア</div>
            <div class="scaled-big-score">${sc.total}</div>
            <div style="font-size:0.84rem;color:var(--text-muted);">/ ${sc.max_total}点（合格目安 ${sc.pass_threshold}）</div>
            <div class="scaled-verdict ${verdictCls}">${escHtml(sc.pass_band)}（${sc.gap_to_pass >= 0 ? "+" : ""}${sc.gap_to_pass}）</div>
          </div>
          <div>
            <p style="margin:0 0 12px;font-weight:700;">${escHtml(sc.band_comment || "")}</p>
            <div class="skill-bars" style="margin-bottom:14px;">
              <div class="skill-bar-row">
                <span class="skill-tag r">R</span>
                <span style="width:128px;font-size:0.84rem;font-weight:700;">Reading (${res.reading.correct}/${res.reading.total})</span>
                <div class="progress-track sm"><div class="progress-fill primary" style="width:${Math.min(100, Math.round((sc.reading / sc.max_skill) * 100))}%"></div></div>
                <span class="skill-num">${sc.reading}</span>
              </div>
              <div class="skill-bar-row">
                <span class="skill-tag w">W</span>
                <span style="width:128px;font-size:0.84rem;font-weight:700;">Writing (${res.writing.score}/${res.writing.max})</span>
                <div class="progress-track sm"><div class="progress-fill amber" style="width:${Math.min(100, Math.round((sc.writing / sc.max_skill) * 100))}%"></div></div>
                <span class="skill-num">${sc.writing}</span>
              </div>
              <div class="skill-bar-row">
                <span class="skill-tag l">L</span>
                <span style="width:128px;font-size:0.84rem;font-weight:700;">Listening (${res.listening.correct}/${res.listening.total})</span>
                <div class="progress-track sm"><div class="progress-fill teal" style="width:${Math.min(100, Math.round((sc.listening / sc.max_skill) * 100))}%"></div></div>
                <span class="skill-num">${sc.listening}</span>
              </div>
            </div>
            <details>
              <summary style="cursor:pointer;font-weight:800;font-size:0.88rem;color:var(--primary);">📊 大問別・品詞カテゴリ別 正答率グラフを開く</summary>
              <div style="margin-top:12px;">
                ${rParts.part1 ? barRow("大問1（短文空所 1–18）", rParts.part1.correct, rParts.part1.total) : ""}
                ${rParts.part2 ? barRow("大問2（長文空所 19–24）", rParts.part2.correct, rParts.part2.total) : ""}
                ${rParts.part3 ? barRow("大問3（長文内容一致 25–31）", rParts.part3.correct, rParts.part3.total) : ""}
                ${lParts.part1 ? barRow("リスニング第1部（1–12）", lParts.part1.correct, lParts.part1.total) : ""}
                ${lParts.part2 ? barRow("リスニング第2部（13–24）", lParts.part2.correct, lParts.part2.total) : ""}
                ${lParts.part3 ? barRow("リスニング第3部（25–29）", lParts.part3.correct, lParts.part3.total) : ""}
                ${
                  cats.length
                    ? `<hr style="border:none;border-top:1px dashed var(--border);margin:10px 0;">
                       <div style="font-size:0.8rem;font-weight:800;color:var(--text-muted);margin-bottom:6px;">大問1 カテゴリ別分析</div>
                       ${cats.filter((c) => c.total > 0).map((c) => barRow(c.label_ja || c.category, c.correct, c.total)).join("")}`
                    : ""
                }
              </div>
            </details>
          </div>
        </div>`;
    } else {
      scorePanel.innerHTML = `
        <div class="info-callout" style="margin-top:0;margin-bottom:16px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
          <div>📖 <strong>${escHtml(ex.title)}</strong> の公式解答・詳細解説<span class="redistribution-only">・Word印刷プレビュー</span>を表示しています（未受験）。</div>
          <button type="button" class="btn btn-sm btn-primary" onclick="window.__mockStart('${escHtml(ex.exam_id)}')">📝 この模試を受験する</button>
        </div>`;
    }

    // Word Export Panel
    docxPanel.innerHTML = `
      <div class="docx-export-panel redistribution-only">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
          <strong>🖨️ Word (.docx) 印刷出力（A3・2段組・2ページ自動収容・UDフォント対応）</strong>
          <span class="tag-chip accent">両面印刷で模試1回分＝A3用紙1枚！</span>
        </div>
        <div class="docx-controls-row">
          <label>出力タイプ
            <select id="rev-docx-type" class="select-sm">
              <option value="question">問題冊子（R＋W＋L選択肢・2P自動縮小）</option>
              <option value="answer">解答・詳細解説・全訳・模範解答・原稿</option>
              <option value="sheet">マークシート＆ライティング解答用紙</option>
            </select>
          </label>
          <label>UDフォント
            <select id="rev-docx-font" class="select-sm">
              <option value="biz_udpgothic" ${state.settings.docx_font === "biz_udpgothic" ? "selected" : ""}>BIZ UDPゴシック（標準推奨）</option>
              <option value="ud_kyokasho" ${state.settings.docx_font === "ud_kyokasho" ? "selected" : ""}>UDデジタル教科書体 NK-R</option>
              <option value="biz_udgothic" ${state.settings.docx_font === "biz_udgothic" ? "selected" : ""}>BIZ UDゴシック</option>
            </select>
          </label>
          <label>用紙向き
            <select id="rev-docx-ori" class="select-sm">
              <option value="portrait" ${state.settings.docx_orientation === "portrait" ? "selected" : ""}>A3縦・2段組（推奨）</option>
              <option value="landscape" ${state.settings.docx_orientation === "landscape" ? "selected" : ""}>A3横・2段組</option>
            </select>
          </label>
          <button type="button" class="btn btn-primary btn-sm redistribution-only" id="rev-docx-dl-btn">⬇ Word (.docx) を出力</button>
        </div>
      </div>`;

    $("#rev-docx-dl-btn").onclick = () => {
      const t = $("#rev-docx-type").value;
      const f = $("#rev-docx-font").value;
      const o = $("#rev-docx-ori").value;
      triggerDocxDownload(ex.exam_id, t, f, o);
    };

    renderReviewDetails(detailPanel, ex, res);
  }

  function renderReviewDetails(container, ex, res) {
    const rMap = {};
    const lMap = {};
    if (res && res.reading && Array.isArray(res.reading.items)) {
      res.reading.items.forEach((it) => (rMap[it.number] = it));
    }
    if (res && res.listening && Array.isArray(res.listening.items)) {
      res.listening.items.forEach((it) => (lMap[it.number] = it));
    }

    const tabsHtml = `
      <div class="section-toolbar">
        <div class="subtab-bar" style="margin:0;">
          <button type="button" class="subtab-btn ${state.reviewSectionTab === "reading" ? "active" : ""}" data-rev-tab="reading">📖 リーディング (1–${READING_TOTAL})</button>
          <button type="button" class="subtab-btn ${state.reviewSectionTab === "writing" ? "active" : ""}" data-rev-tab="writing">✍️ ライティング (要約・意見論述)</button>
          <button type="button" class="subtab-btn ${state.reviewSectionTab === "listening" ? "active" : ""}" data-rev-tab="listening">🎧 リスニング (1–${LISTENING_TOTAL})</button>
        </div>
        ${
          res && state.reviewSectionTab !== "writing"
            ? `<div class="filter-pills">
                <button type="button" class="filter-pill ${state.reviewFilter === "all" ? "active" : ""}" data-rev-filter="all">全問</button>
                <button type="button" class="filter-pill ${state.reviewFilter === "wrong" ? "active" : ""}" data-rev-filter="wrong">不正解のみ</button>
              </div>`
            : ""
        }
      </div>
      <p style="font-size:0.83rem;color:var(--text-muted);margin:-6px 0 14px;">
        💡 <strong>クリック日英バイリンガル音読：</strong> 英文・日本語解説・重要語句チップをクリックすると、その場でネイティブ音声が再生されます。
      </p>`;

    let bodyHtml = "";
    if (state.reviewSectionTab === "reading") {
      const p1 = (ex.reading && ex.reading.part1) || [];
      const p2 = (ex.reading && ex.reading.part2) || [];
      const p3 = (ex.reading && ex.reading.part3) || [];

      const passFilter = (qnum) => {
        if (state.reviewFilter !== "wrong" || !res) return true;
        return rMap[qnum] && !rMap[qnum].is_correct;
      };

      const renderBadge = (qnum, correctAns) => {
        const it = rMap[qnum];
        if (!it) return `<span class="status-badge completed">正解: ${correctAns}</span>`;
        return it.is_correct
          ? `<span class="status-badge completed">✅ 正解（あなた: ${it.user_answer}）</span>`
          : `<span class="status-badge fail">❌ 不正解（あなた: ${it.user_answer || "未回答"} ／ 正解: ${correctAns}）</span>`;
      };

      bodyHtml += `<h3 style="margin:8px 0 12px;">大問1（短文語句空所補充 1–18）</h3>`;
      bodyHtml += p1
        .filter((q) => passFilter(q.number))
        .map((q) => {
          const filledPrompt = String(q.prompt || "").replace(/\(\s*\)/, q.choices[q.answer - 1] || "");
          return `
            <article class="question-card">
              <div class="q-header">
                <span class="q-num-pill">(${q.number}) <span class="tag-chip">${escHtml(CATEGORY_LABELS[q.category] || "")}</span></span>
                ${renderBadge(q.number, q.answer)}
              </div>
              <div class="q-prompt clickable-speech" data-speak-en="${escHtml(filledPrompt)}">${highlightBlanks(q.prompt)}</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
                ${(q.choices || [])
                  .map((c, i) => `<span class="tag-chip ${i + 1 === q.answer ? "accent" : ""}">${i + 1}. ${escHtml(c)}</span>`)
                  .join("")}
              </div>
              <div class="explanation-box">
                <div style="margin-bottom:4px;"><strong>全訳：</strong>${escHtml(q.translation || "")}</div>
                <div class="clickable-speech" data-speak-ja="${escHtml(q.explanation || "")}"><strong>解説：</strong>${escHtml(q.explanation || "")}</div>
              </div>
              ${renderVocabChips(q.key_vocab)}
            </article>`;
        })
        .join("");

      bodyHtml += `<h3 style="margin:20px 0 12px;">大問2（長文語句空所補充 19–24）</h3>`;
      bodyHtml += p2
        .map((p) => {
          const qs = (p.questions || []).filter((q) => passFilter(q.number));
          if (!qs.length) return "";
          const transKey = `p2_${p.label}`;
          const showT = Boolean(state.reviewShowTrans[transKey]);
          return `
            <div class="card">
              <div class="q-header">
                <strong>大問${escHtml(p.label)}: ${escHtml(p.title)}</strong>
                <button type="button" class="btn btn-xs btn-secondary" data-toggle-trans="${transKey}">${showT ? "全訳を閉じる" : "📄 段落全訳を表示"}</button>
              </div>
              ${(p.paragraphs || [])
                .map(
                  (para, i) => `
                <p class="passage-para clickable-speech" data-speak-en="${escHtml(para)}">${highlightBlanks(para)}</p>
                ${showT && p.paragraph_translations && p.paragraph_translations[i] ? `<p style="font-size:0.86rem;color:var(--text-muted);margin:-6px 0 14px;padding-left:10px;border-left:2px solid var(--border);">${escHtml(p.paragraph_translations[i])}</p>` : ""}`
                )
                .join("")}
              ${qs
                .map(
                  (q) => `
                <div class="explanation-box" style="margin-top:10px;">
                  <div class="q-header" style="margin-bottom:6px;">
                    <strong>空所 (${q.number}) — 正解: ${q.answer}. ${escHtml((q.choices || [])[q.answer - 1] || "")}</strong>
                    ${renderBadge(q.number, q.answer)}
                  </div>
                  <div class="clickable-speech" data-speak-ja="${escHtml(q.explanation || "")}">${escHtml(q.explanation || "")}</div>
                  ${renderVocabChips(q.key_vocab)}
                </div>`
                )
                .join("")}
            </div>`;
        })
        .join("");

      bodyHtml += `<h3 style="margin:20px 0 12px;">大問3（長文内容一致 25–31）</h3>`;
      bodyHtml += p3
        .map((p) => {
          const qs = (p.questions || []).filter((q) => passFilter(q.number));
          if (!qs.length) return "";
          const transKey = `p3_${p.label}`;
          const showT = Boolean(state.reviewShowTrans[transKey]);
          return `
            <div class="card">
              <div class="q-header">
                <strong>大問${escHtml(p.label)}: ${escHtml(p.title)}</strong>
                <button type="button" class="btn btn-xs btn-secondary" data-toggle-trans="${transKey}">${showT ? "全訳を閉じる" : "📄 段落全訳を表示"}</button>
              </div>
              ${(p.paragraphs || [])
                .map(
                  (para, i) => `
                <p class="passage-para clickable-speech" data-speak-en="${escHtml(para)}">${escHtml(para)}</p>
                ${showT && p.paragraph_translations && p.paragraph_translations[i] ? `<p style="font-size:0.86rem;color:var(--text-muted);margin:-6px 0 14px;padding-left:10px;border-left:2px solid var(--border);">${escHtml(p.paragraph_translations[i])}</p>` : ""}`
                )
                .join("")}
              ${qs
                .map(
                  (q) => `
                <div class="explanation-box" style="margin-top:10px;">
                  <div class="q-header" style="margin-bottom:6px;">
                    <strong class="clickable-speech" data-speak-en="${escHtml(q.question || "")}">(${q.number}) ${escHtml(q.question || "")}</strong>
                    ${renderBadge(q.number, q.answer)}
                  </div>
                  ${q.question_ja ? `<div style="font-size:0.84rem;color:var(--text-muted);margin-bottom:4px;">${escHtml(q.question_ja)}</div>` : ""}
                  <div style="margin:4px 0;"><strong>正解：${q.answer}.</strong> ${escHtml((q.choices || [])[q.answer - 1] || "")} ${q.choices_ja && q.choices_ja[q.answer - 1] ? `（${escHtml(q.choices_ja[q.answer - 1])}）` : ""}</div>
                  ${q.evidence ? `<div class="evidence-box clickable-speech" data-speak-en="${escHtml(q.evidence)}"><strong>根拠文：</strong>${escHtml(q.evidence)}</div>` : ""}
                  <div class="clickable-speech" data-speak-ja="${escHtml(q.explanation || "")}" style="margin-top:6px;">${escHtml(q.explanation || "")}</div>
                  ${renderVocabChips(q.key_vocab)}
                </div>`
                )
                .join("")}
            </div>`;
        })
        .join("");
    } else if (state.reviewSectionTab === "writing") {
      const sum = (ex.writing && ex.writing.summary) || {};
      const ess = (ex.writing && ex.writing.essay) || {};
      const sumRes = res && res.writing && res.writing.summary;
      const essRes = res && res.writing && res.writing.essay;
      const sumShowSrc = Boolean(state.reviewShowTrans["w_sum_src"]);

      const selfSliders = (task) => {
        const sc = state.reviewSelfScores[task];
        const total = sc.content + sc.structure + sc.vocabulary + sc.grammar;
        return `
          <div style="margin-top:12px;padding:12px;border-radius:10px;background:var(--bg-subtle);">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
              <strong style="font-size:0.86rem;">✏️ 4観点セルフ採点（0〜4点 × 4項目）</strong>
              <span class="status-badge completed" id="self-total-${task}">合計 ${total} / 16点</span>
            </div>
            <div class="rubric-grid">
              ${[
                ["content", "内容"],
                ["structure", "構成"],
                ["vocabulary", "語彙"],
                ["grammar", "文法"],
              ]
                .map(
                  ([k, lbl]) => `
                <label class="rubric-cell" style="display:block;">
                  <div class="r-label">${lbl}: <strong id="self-val-${task}-${k}">${sc[k]}</strong>/4</div>
                  <input type="range" min="0" max="4" value="${sc[k]}" data-self-task="${task}" data-self-key="${k}" style="width:100%;">
                </label>`
                )
                .join("")}
            </div>
          </div>`;
      };

      bodyHtml = `
        <div class="card">
          <div class="q-header">
            <h3 style="margin:0;">✍️ 大問4：英文要約（${SUMMARY_MIN_WORDS}〜${SUMMARY_MAX_WORDS}語）</h3>
            <button type="button" class="btn btn-xs btn-secondary" data-toggle-trans="w_sum_src">${sumShowSrc ? "原文・全訳を閉じる" : "📄 原文3段落＆日本語訳を表示"}</button>
          </div>
          ${
            sumShowSrc
              ? `<div class="source-translation-box" style="margin-bottom:14px;">
                  ${(sum.source_paragraphs || [])
                    .map(
                      (para, i) => `
                    <p class="clickable-speech" data-speak-en="${escHtml(para)}" style="font-family:var(--font-en);color:var(--text);"><strong>[第${i + 1}段落]</strong> ${escHtml(para)}</p>
                    ${sum.source_translations && sum.source_translations[i] ? `<p style="margin:-4px 0 10px;padding-left:10px;border-left:2px solid var(--border);">${escHtml(sum.source_translations[i])}</p>` : ""}`
                    )
                    .join("")}
                </div>`
              : ""
          }
          ${sumRes && sumRes.text ? `<div class="explanation-box" style="margin-bottom:12px;"><strong>あなたの解答（${sumRes.word_count}語）：</strong><p class="passage-para" style="margin:6px 0 0;">${escHtml(sumRes.text)}</p>${renderWritingFeedbackHtml(sumRes)}</div>` : ""}
          <div style="background:var(--bg-emerald-soft);padding:14px 16px;border-radius:10px;border-left:4px solid var(--emerald);">
            <strong>✨ 模範解答（${countWords(sum.model_answer || "")}語）</strong>
            <p class="passage-para clickable-speech" data-speak-en="${escHtml(sum.model_answer || "")}" style="margin:6px 0;">${escHtml(sum.model_answer || "")}</p>
            <div style="font-size:0.86rem;color:var(--text-muted);">${escHtml(sum.model_answer_ja || "")}</div>
          </div>
          ${
            Array.isArray(sum.key_points) && sum.key_points.length
              ? `<div class="explanation-box" style="margin-top:10px;">
                  <strong>3段落の必須要点チェック：</strong>
                  <ul style="margin:6px 0 0;padding-left:20px;">
                    ${sum.key_points.map((kp) => `<li><strong>第${kp.paragraph || ""}段落：</strong>${escHtml(kp.point_ja || "")}</li>`).join("")}
                  </ul>
                </div>`
              : ""
          }
          <div class="explanation-box clickable-speech" data-speak-ja="${escHtml(sum.explanation || "")}"><strong>解説・言い換えのポイント：</strong>${escHtml(sum.explanation || "")}</div>
          ${renderVocabChips(sum.useful_expressions)}
          ${selfSliders("summary")}
        </div>

        <div class="card">
          <h3>✍️ 大問5：意見論述・エッセイ（${ESSAY_MIN_WORDS}〜${ESSAY_MAX_WORDS}語）</h3>
          <p><strong>TOPIC:</strong> <span class="clickable-speech" data-speak-en="${escHtml(ess.topic || "")}" style="font-family:var(--font-en);">${escHtml(ess.topic || "")}</span></p>
          <p style="font-size:0.86rem;color:var(--text-muted);margin-top:-6px;">${escHtml(ess.topic_ja || "")}</p>
          ${
            Array.isArray(ess.points) && ess.points.length
              ? `<div style="margin:10px 0 14px;">
                  ${renderEssayPointsChipsHtml(ess.points, (essRes && essRes.text) || "", essRes && (essRes.points_used || essRes.matched_points))}
                </div>`
              : ""
          }
          ${essRes && essRes.text ? `<div class="explanation-box" style="margin-bottom:12px;"><strong>あなたの解答（${essRes.word_count}語）：</strong><p class="passage-para" style="margin:6px 0 0;">${escHtml(essRes.text)}</p>${renderWritingFeedbackHtml(essRes)}</div>` : ""}
          <div class="writing-layout">
            <div style="background:var(--bg-emerald-soft);padding:14px 16px;border-radius:10px;border-left:4px solid var(--emerald);">
              <strong>👍 模範解答（賛成・Agree：${countWords(ess.model_answer_agree || "")}語）</strong>
              <p class="passage-para clickable-speech" data-speak-en="${escHtml(ess.model_answer_agree || "")}" style="margin:6px 0;">${escHtml(ess.model_answer_agree || "")}</p>
              <div style="font-size:0.84rem;color:var(--text-muted);">${escHtml(ess.model_answer_agree_ja || "")}</div>
            </div>
            <div style="background:var(--bg-primary-soft);padding:14px 16px;border-radius:10px;border-left:4px solid var(--primary);">
              <strong>👎 模範解答（反対・Disagree：${countWords(ess.model_answer_disagree || "")}語）</strong>
              <p class="passage-para clickable-speech" data-speak-en="${escHtml(ess.model_answer_disagree || "")}" style="margin:6px 0;">${escHtml(ess.model_answer_disagree || "")}</p>
              <div style="font-size:0.84rem;color:var(--text-muted);">${escHtml(ess.model_answer_disagree_ja || "")}</div>
            </div>
          </div>
          <div class="explanation-box clickable-speech" data-speak-ja="${escHtml(ess.explanation || "")}"><strong>解説・構成のコツ：</strong>${escHtml(ess.explanation || "")}</div>
          ${renderVocabChips(ess.useful_expressions)}
          ${selfSliders("essay")}
        </div>`;
    } else if (state.reviewSectionTab === "listening") {
      const passLFilter = (qnum) => {
        if (state.reviewFilter !== "wrong" || !res) return true;
        return lMap[qnum] && !lMap[qnum].is_correct;
      };

      const renderLBadge = (qnum, ans) => {
        const st = lMap[qnum];
        if (!st) return `<span class="status-badge completed">正解: ${ans}</span>`;
        return st.is_correct
          ? `<span class="status-badge completed">✅ 正解（あなた: ${st.user_answer}）</span>`
          : `<span class="status-badge fail">❌ 不正解（あなた: ${st.user_answer || "未回答"} ／ 正解: ${ans}）</span>`;
      };

      // Part 1 (No.1-12 Dialogues)
      const p1Html = getListeningPart1(ex)
        .filter((it) => passLFilter(it.number))
        .map((item) => {
          const scriptContent = (item.dialogue || [])
            .map((t) => {
              const sp = normalizeSpeaker(t.speaker);
              return `<div class="dialogue-line">
                <span class="speaker-badge ${sp.code}">${escHtml(sp.label)}</span>
                <div>
                  <div class="clickable-speech" style="font-family:var(--font-en);" data-speak-en="${escHtml(t.text)}" data-gender="${sp.gender}">${escHtml(t.text)}</div>
                  <div style="font-size:0.82rem;color:var(--text-muted);">${escHtml(t.ja || "")}</div>
                </div>
              </div>`;
            })
            .join("");

          return `
            <article class="question-card">
              <div class="q-header">
                <div style="display:flex;align-items:center;gap:8px;">
                  <span class="q-num-pill">No.${item.number}</span>
                  <button type="button" class="btn btn-xs btn-primary" data-rev-play-listening="${item.number}" data-part="1">▶ この問題を聴く</button>
                </div>
                ${renderLBadge(item.number, item.answer)}
              </div>
              <div class="script-reveal-box" style="margin-top:0;">${scriptContent}</div>
              <div style="margin-top:10px;">
                <strong class="clickable-speech" data-speak-en="${escHtml(item.question || "")}">Q: ${escHtml(item.question || "")}</strong>
                <div style="font-size:0.83rem;color:var(--text-muted);">${escHtml(item.question_ja || "")}</div>
              </div>
              <div style="margin-top:8px;display:flex;flex-direction:column;gap:4px;font-size:0.88rem;">
                ${(item.choices || [])
                  .map(
                    (c, i) => `<div style="${i + 1 === item.answer ? "font-weight:800;color:var(--emerald);" : ""}">
                      ${i + 1}. ${escHtml(c)} ${item.choices_ja && item.choices_ja[i] ? `（${escHtml(item.choices_ja[i])}）` : ""}
                    </div>`
                  )
                  .join("")}
              </div>
              <div class="explanation-box clickable-speech" data-speak-ja="${escHtml(item.explanation || "")}"><strong>解説：</strong>${escHtml(item.explanation || "")}</div>
              ${renderVocabChips(item.key_vocab)}
            </article>`;
        })
        .join("");

      // Part 2 (Passages A-F, 2 Qs each = No.13-24)
      const p2Html = getListeningPart2Passages(ex)
        .map((psg) => {
          const qs = (psg.questions || []).filter((q) => passLFilter(q.number));
          if (!qs.length) return "";
          const firstNum = psg.questions[0] ? psg.questions[0].number : "";
          const lastNum = psg.questions.length > 1 ? psg.questions[psg.questions.length - 1].number : firstNum;
          const gender = normalizeGender(psg.speaker_gender);

          return `
            <section class="listening-passage-card">
              <div class="passage-card-head">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                  <span class="passage-label" style="margin:0;">Passage ${escHtml(psg.label)} (No.${firstNum}–${lastNum})</span>
                  <strong>${escHtml(psg.title || "")}</strong>
                </div>
                <button type="button" class="btn btn-xs btn-primary" data-rev-play-passage="${escHtml(psg.label)}">▶ Passage ${escHtml(psg.label)} を聴く</button>
              </div>
              <div class="script-reveal-box" style="margin-top:0;margin-bottom:14px;">
                <div class="clickable-speech" style="font-family:var(--font-en);line-height:1.75;" data-speak-en="${escHtml(psg.passage || "")}" data-gender="${gender}">${escHtml(psg.passage || "")}</div>
                <div style="font-size:0.84rem;color:var(--text-muted);margin-top:8px;padding-top:8px;border-top:1px dashed var(--border);">${escHtml(psg.passage_ja || "")}</div>
              </div>
              <div class="passage-subquestions-grid">
                ${qs
                  .map(
                    (q) => `
                  <div class="passage-subquestion">
                    <div class="q-header">
                      <span class="q-num-pill">No.${q.number}</span>
                      ${renderLBadge(q.number, q.answer)}
                    </div>
                    <div style="margin-bottom:8px;">
                      <strong class="clickable-speech" data-speak-en="${escHtml(q.question || "")}">Q: ${escHtml(q.question || "")}</strong>
                      <div style="font-size:0.82rem;color:var(--text-muted);">${escHtml(q.question_ja || "")}</div>
                    </div>
                    <div style="display:flex;flex-direction:column;gap:4px;font-size:0.86rem;">
                      ${(q.choices || [])
                        .map(
                          (c, i) => `<div style="${i + 1 === q.answer ? "font-weight:800;color:var(--emerald);" : ""}">
                            ${i + 1}. ${escHtml(c)} ${q.choices_ja && q.choices_ja[i] ? `（${escHtml(q.choices_ja[i])}）` : ""}
                          </div>`
                        )
                        .join("")}
                    </div>
                    <div class="explanation-box clickable-speech" data-speak-ja="${escHtml(q.explanation || "")}"><strong>解説：</strong>${escHtml(q.explanation || "")}</div>
                    ${renderVocabChips(q.key_vocab)}
                  </div>`
                  )
                  .join("")}
              </div>
            </section>`;
        })
        .join("");

      // Part 3 (Real-Life No.25-29)
      const p3Html = getListeningPart3(ex)
        .filter((it) => passLFilter(it.number))
        .map((item) => {
          const gender = normalizeGender(item.speaker_gender);
          return `
            <article class="question-card reallife-card">
              <div class="q-header">
                <div style="display:flex;align-items:center;gap:8px;">
                  <span class="q-num-pill">No.${item.number} <span class="tag-chip accent">Real-Life</span></span>
                  <button type="button" class="btn btn-xs btn-primary" data-rev-play-listening="${item.number}" data-part="3">▶ 放送音声を聴く</button>
                </div>
                ${renderLBadge(item.number, item.answer)}
              </div>
              <div class="reallife-brief-grid">
                <div class="reallife-situation-box">
                  <div class="reallife-box-label">📋 Situation（状況）</div>
                  <div class="reallife-box-text clickable-speech" data-speak-en="${escHtml(item.situation || "")}">${escHtml(item.situation || "")}</div>
                  ${item.situation_ja ? `<div class="reallife-box-ja">${escHtml(item.situation_ja)}</div>` : ""}
                </div>
                <div class="reallife-question-box">
                  <div class="reallife-box-label">❓ Question（質問）</div>
                  <div class="reallife-box-text clickable-speech" data-speak-en="${escHtml(item.question || "")}">${escHtml(item.question || "")}</div>
                  ${item.question_ja ? `<div class="reallife-box-ja">${escHtml(item.question_ja)}</div>` : ""}
                </div>
              </div>
              <div class="script-reveal-box" style="margin-top:0;">
                <div style="font-weight:800;color:var(--primary);margin-bottom:5px;">📢 放送音声（Announcement）</div>
                <div class="clickable-speech" style="font-family:var(--font-en);line-height:1.75;" data-speak-en="${escHtml(item.announcement || "")}" data-gender="${gender}">${escHtml(item.announcement || "")}</div>
                <div style="font-size:0.84rem;color:var(--text-muted);margin-top:6px;">${escHtml(item.announcement_ja || "")}</div>
              </div>
              <div style="margin-top:10px;display:flex;flex-direction:column;gap:4px;font-size:0.88rem;">
                ${(item.choices || [])
                  .map(
                    (c, i) => `<div style="${i + 1 === item.answer ? "font-weight:800;color:var(--emerald);" : ""}">
                      ${i + 1}. ${escHtml(c)} ${item.choices_ja && item.choices_ja[i] ? `（${escHtml(item.choices_ja[i])}）` : ""}
                    </div>`
                  )
                  .join("")}
              </div>
              <div class="explanation-box clickable-speech" data-speak-ja="${escHtml(item.explanation || "")}"><strong>解説：</strong>${escHtml(item.explanation || "")}</div>
              ${renderVocabChips(item.key_vocab)}
            </article>`;
        })
        .join("");

      bodyHtml = `
        <h3 style="margin:8px 0 12px;">リスニング 第1部（対話文 No.1–12）</h3>
        ${p1Html || `<p style="color:var(--text-muted);">該当する問題はありません。</p>`}
        <h3 style="margin:22px 0 12px;">リスニング 第2部（パッセージ A–F / No.13–24）</h3>
        ${p2Html || `<p style="color:var(--text-muted);">該当する問題はありません。</p>`}
        <h3 style="margin:22px 0 12px;">リスニング 第3部（Real-Life形式 No.25–29）</h3>
        ${p3Html || `<p style="color:var(--text-muted);">該当する問題はありません。</p>`}`;
    }

    container.innerHTML = tabsHtml + bodyHtml;
  }

  function renderVocabChips(list) {
    if (!Array.isArray(list) || !list.length) return "";
    return `<div class="vocab-chips">
      ${list
        .map(
          (v) => `<button type="button" class="vocab-chip" data-speak-en="${escHtml(v.en || "")}" title="クリックして英語発音を再生">
            🔊 <strong>${escHtml(v.en || "")}</strong> <span>${escHtml(v.ja || "")}</span>
          </button>`
        )
        .join("")}
    </div>`;
  }

  // --------------------------------------------------------------------------
  // VIEW 4: PAST EXAM ANALYSIS & PASS STRATEGY
  // --------------------------------------------------------------------------
  async function ensureAnalysisLoaded() {
    const container = $("#analysis-container");
    if (!state.analysisData) {
      try {
        state.analysisData = await apiJson("/api/analysis");
      } catch {
        state.analysisData = {};
      }
    }
    renderAnalysisView(container, state.analysisData || {});
  }

  function renderAnalysisView(container, data) {
    const rawSessions = Array.isArray(data.sessions) ? data.sessions : [];

    const sessionRows = rawSessions.length
      ? rawSessions.map((s) => {
          const p1 = s.part1_analysis || {};
          const cb = p1.category_breakdown || {};
          const getCnt = (k) => {
            const v = cb[k];
            if (typeof v === "number") return v;
            if (v && typeof v.count === "number") return v.count;
            return null;
          };
          const vCnt = getCnt("verbs");
          const nCnt = getCnt("nouns");
          const aCnt = getCnt("adjectives_adverbs") ?? ((getCnt("adjectives") || 0) + (getCnt("adverbs") || 0) || null);
          const iCnt = getCnt("idioms_phrasal_verbs") ?? getCnt("idioms_and_phrasal_verbs") ?? getCnt("idioms");
          const p1Text =
            vCnt != null || iCnt != null
              ? `動詞${vCnt ?? "-"}・名詞${nCnt ?? "-"}・形/副${aCnt ?? "-"}・熟語${iCnt ?? "-"}（計${p1.total_questions || 18}問）`
              : s.part1_summary || "全18問（語彙15＋熟語3）";

          const p2 = s.part2_analysis || {};
          const p2a = p2["2A"] || p2.part_2A || p2.passage_2A || {};
          const p2b = p2["2B"] || p2.part_2B || p2.passage_2B || {};
          const p2aW = p2a.approx_word_count_completed || p2a.approx_word_count_filled || p2a.approx_word_count || p2a.approx_word_count_excluding_blanks;
          const p2bW = p2b.approx_word_count_completed || p2b.approx_word_count_filled || p2b.approx_word_count || p2b.approx_word_count_excluding_blanks;
          const p2Text = p2aW || p2bW ? `2A 約${p2aW || 290}語 / 2B 約${p2bW || 290}語` : s.part2_words || "2A・2B 各約290語";

          const p3 = s.part3_analysis || {};
          const p3a = p3["3A"] || p3.part_3A || p3.passage_3A || {};
          const p3b = p3["3B"] || p3.part_3B || p3.passage_3B || {};
          const p3aW = p3a.approx_word_count_body || p3a.approx_word_count;
          const p3bW = p3b.approx_word_count_body || p3b.approx_word_count;
          const p3Text = p3aW || p3bW ? `3A(記事) 約${p3aW || 370}語 / 3B(記事) 約${p3bW || 490}語` : s.part3_words || "記事2題（計7問）";

          const wa = s.writing_analysis || {};
          const wSum = wa.summary || {};
          const wEss = wa.essay || {};
          const sumText = wSum.topic_domain
            ? `${String(wSum.topic_domain).split("(")[0].trim()}（${wSum.source_approx_word_count || 205}語→模範${wSum.model_answer_word_count || 65}語）`
            : s.summary_theme || "3段落約205語→60〜70語";
          const essText = wEss.topic_theme || wEss.topic_domain
            ? `${String(wEss.topic_theme || wEss.topic_domain).split("(")[0].trim()}（模範${wEss.model_answer_word_count || 135}語）`
            : s.essay_theme || "賛否＋POINTS 4語（2つ使用）";

          const la = s.listening_analysis || {};
          const lp1 = la.part1 || {};
          const lp2 = la.part2 || {};
          const lp3 = la.part3 || {};
          const lp1W = lp1.average_word_count_per_dialogue || lp1.avg_word_count;
          const lp2W = lp2.average_word_count_per_passage || lp2.average_word_count_per_monologue || lp2.avg_word_count;
          const lp3W = lp3.average_word_count_per_announcement || lp3.avg_word_count;
          const lText =
            lp1W || lp2W || lp3W
              ? `第1部(${Math.round(lp1W || 75)}語) / 第2部(${Math.round(lp2W || 135)}語×6) / 第3部 Real-Life(${Math.round(lp3W || 110)}語×5)`
              : s.listening_note || "全29問（第1部12＋第2部12＋第3部5）";

          return {
            session: s.session || "",
            label: s.label || `${s.session || ""}回`,
            p1Text,
            p2Text,
            p3Text,
            sumText,
            essText,
            lText,
            takeaways: Array.isArray(s.key_takeaways_ja) ? s.key_takeaways_ja : [],
          };
        })
      : [
          {
            session: "2025-3",
            label: "2025年度 第3回",
            p1Text: "動詞5・名詞5・形/副5・熟語3（計18問）",
            p2Text: "2A 約290語 / 2B 約295語",
            p3Text: "3A(記事) 約370語 / 3B(記事) 約490語",
            sumText: "環境・社会・経済（約205語→60–70語）",
            essText: "社会政策に関する賛否（4 POINTS・120–150語）",
            lText: "第1部12問 / 第2部6題12問 / 第3部Real-Life 5問",
            takeaways: [],
          },
        ];

    // Aggregate average Part 1 category ratios across sessions (18 questions)
    let sumV = 0, sumN = 0, sumA = 0, sumI = 0, cntSessions = 0;
    rawSessions.forEach((s) => {
      const cb = (s.part1_analysis && s.part1_analysis.category_breakdown) || null;
      if (!cb) return;
      const g = (k) => (typeof cb[k] === "number" ? cb[k] : cb[k] && typeof cb[k].count === "number" ? cb[k].count : 0);
      const v = g("verbs");
      const n = g("nouns");
      const a = g("adjectives_adverbs") || g("adjectives") + g("adverbs");
      const id = g("idioms_phrasal_verbs") || g("idioms_and_phrasal_verbs") || g("idioms");
      if (v + n + a + id > 0) {
        sumV += v; sumN += n; sumA += a; sumI += id; cntSessions += 1;
      }
    });
    const part1Denom = cntSessions > 0 ? Math.max(1, sumV + sumN + sumA + sumI) : 18;
    const part1Ratios = cntSessions > 0
      ? [
          { label: "動詞（Vocab Verb）", count: (sumV / cntSessions).toFixed(1), pct: Math.round((sumV / part1Denom) * 100) },
          { label: "名詞（Vocab Noun）", count: (sumN / cntSessions).toFixed(1), pct: Math.round((sumN / part1Denom) * 100) },
          { label: "形容詞・副詞", count: (sumA / cntSessions).toFixed(1), pct: Math.round((sumA / part1Denom) * 100) },
          { label: "熟語・句動詞", count: (sumI / cntSessions).toFixed(1), pct: Math.round((sumI / part1Denom) * 100) },
        ]
      : [
          { label: "動詞（Vocab Verb）", count: "5.0", pct: 28 },
          { label: "名詞（Vocab Noun）", count: "5.0", pct: 28 },
          { label: "形容詞・副詞", count: "5.0", pct: 28 },
          { label: "熟語・句動詞", count: "3.0", pct: 16 },
        ];

    // Time allocation (90 min with graceful fallback to 85min)
    const rawTimeAlloc =
      (Array.isArray(data.time_allocation_90min) && data.time_allocation_90min.length && data.time_allocation_90min) ||
      (Array.isArray(data.time_allocation_85min) && data.time_allocation_85min.length && data.time_allocation_85min) ||
      null;
    const timeAlloc = rawTimeAlloc || [
      { section: "大問1（18問）", minutes: 12, tip: "1問40秒ペース。大学中級語彙は即断即決。" },
      { section: "大問2（6問）", minutes: 14, tip: "2A・2B各7分。前後の論理展開（因果・対比）を掴む。" },
      { section: "大問3（7問）", minutes: 24, tip: "3A(10分)＋3B(14分)。設問先読み＋段落順スキャン。" },
      { section: "大問4 要約", minutes: 15, tip: "3段落の要点抽出→パラフレーズ→60〜70語調整。" },
      { section: "大問5 論述", minutes: 20, tip: "4 POINTSから2つ選択→4段落構成120〜150語。" },
      { section: "見直し", minutes: 5, tip: "マークずれ・語数・文法ミスの最終確認。" },
    ];
    const segColors = ["#1e3a5f", "#2b588e", "#0284c7", "#d97706", "#0f766e", "#475569"];
    const totalMins = timeAlloc.reduce((acc, x) => acc + (Number(x.minutes) || 0), 0) || WRITTEN_MINUTES;

    // Writing Templates
    const wt = data.writing_templates || {};
    const sumTpl = wt.summary_template || {
      title: `大問4（英文要約 ${SUMMARY_MIN_WORDS}〜${SUMMARY_MAX_WORDS}語）高得点テンプレート`,
      steps: [
        "【第1文（導入・背景）】In recent years, [主題の言い換え] has attracted growing attention due to [背景].",
        "【第2文（利点・根拠）】Proponents point out that it can [利点1の言い換え] while also [利点2の言い換え].",
        "【第3文（課題・懸念）】Nevertheless, critics warn that [課題1] and [課題2] remain serious obstacles.",
      ],
      paraphrase_tips: [
        "5語以上の本文連続コピーを避け、類義語・品詞変換で言い換える",
        "具体例や細部の数値は省き、3段落すべての核心を均等にカバー",
        `語数は必ず ${SUMMARY_MIN_WORDS}〜${SUMMARY_MAX_WORDS}語 に収める`,
      ],
    };
    const essTpl = wt.essay_template || {
      title: `大問5（意見論述 ${ESSAY_MIN_WORDS}〜${ESSAY_MAX_WORDS}語・4段落）高得点テンプレート`,
      steps: [
        "【第1段落（導入）】I agree (disagree) with the view that [TOPIC]. This essay will examine two key aspects: [POINT 1] and [POINT 2].",
        "【第2段落（本論1）】First, regarding [POINT 1], [主張と理由]. For instance, [具体的根拠や影響].",
        "【第3段落（本論2）】Second, from the perspective of [POINT 2], [2つ目の理由]. Consequently, [結果・効果].",
        "【第4段落（結論）】In conclusion, considering both [POINT 1] and [POINT 2], I firmly believe that [立場の再確認].",
      ],
      score_boosters: [
        "提示された4つのPOINTSから必ず2つを選び、段落ごとに明確に論じる",
        `${ESSAY_MIN_WORDS}〜${ESSAY_MAX_WORDS}語・4段落（序論→本論1→本論2→結論）を厳守`,
        "academicな接続表現（Furthermore / Consequently / Nevertheless）を活用",
      ],
    };

    const allTakeaways = [];
    const seenT = new Set();
    const pushT = (txt) => {
      const s = String(txt || "").trim();
      if (s && !seenT.has(s)) {
        seenT.add(s);
        allTakeaways.push(s);
      }
    };
    (data.key_takeaways_ja || []).forEach(pushT);
    sessionRows.forEach((sr) => sr.takeaways.slice(0, 3).forEach(pushT));
    if (!allTakeaways.length) {
      pushT("大問1は全18問中15問が大学中級レベル（CEFR B2–C1）の単一語彙です。語彙道場で頻出動詞・名詞・形容詞を反復すると安定して14/18問以上を狙えます。");
      pushT(`ライティング2題（要約60–70語＋意見論述120–150語）で換算スコア ${MAX_SKILL_SCORE}点（全体の1/3）を占めるため、語数厳守とパラフレーズ力が合格目安 ${PASS_SCORE}点 突破の最大の鍵です。`);
      pushT("リスニング第3部（Real-Life形式・5問）は放送前の10秒間でSituationとQuestionの条件を把握することで正答率が飛躍的に高まります。");
    }

    const planPhases = Array.isArray(data.january_study_plan) && data.january_study_plan.length
      ? data.january_study_plan
      : Array.isArray(data.study_plan) && data.study_plan.length
      ? data.study_plan
      : [
          { phase: "Phase 1（第1〜10回）", goal: "B2–C1形式慣れ＆中核語彙定着", advice: "練習モードとクリック音読で精読し、要約60–70語・意見論述120–150語の型を定着させます。" },
          { phase: "Phase 2（第11〜20回）", goal: `${WRITTEN_MINUTES}分完走＆換算スコア ${PASS_SCORE}突破`, advice: "本番モード＆A3二段Word印刷で実戦演習し、間違い直しノートとPart 2/3リスニングを強化します。" },
          { phase: "Phase 3（第21〜30回）", goal: "安定合格圏＆直前仕上げ", advice: `全${LISTENING_TOTAL}問連続再生と1.15x速聴で耳を慣らし、換算スコア 1860以上を安定して狙います。` },
        ];
    const phaseColors = ["#1e3a5f", "#0284c7", "#d97706", "#0f766e"];

    const days = Math.max(7, daysUntil(state.settings.target_exam_date || "2027-01-24") || 60);
    const weeks = Math.max(2, Math.ceil(days / 7));

    container.innerHTML = `
      <div class="card">
        <h3>📈 ${escHtml(data.title || "大学中級レベル英語（CEFR B2–C1）最新3回出題傾向の徹底比較")}</h3>
        <p style="font-size:0.86rem;color:var(--text-muted);margin-top:-4px;">
          ${escHtml(data.source_note || "2024年度リニューアル後の最新3回分の公開統計傾向に基づき、全30回のオリジナル模擬試験を設計しています。")}
        </p>
        <div style="overflow-x:auto;">
          <table class="data-table">
            <thead>
              <tr>
                <th>実施回</th>
                <th>大問1（18問）</th>
                <th>大問2（2A/2B）</th>
                <th>大問3（3A/3B）</th>
                <th>大問4 要約</th>
                <th>大問5 意見論述</th>
                <th>リスニング（29問）</th>
              </tr>
            </thead>
            <tbody>
              ${sessionRows
                .map(
                  (s) => `
                <tr>
                  <td><strong>${escHtml(s.label)}</strong></td>
                  <td>${escHtml(s.p1Text)}</td>
                  <td>${escHtml(s.p2Text)}</td>
                  <td>${escHtml(s.p3Text)}</td>
                  <td>${escHtml(s.sumText)}</td>
                  <td>${escHtml(s.essText)}</td>
                  <td>${escHtml(s.lText)}</td>
                </tr>`
                )
                .join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="writing-layout" style="margin-bottom:18px;">
        <div class="card" style="margin-bottom:0;">
          <h3>📊 大問1（18問）品詞・熟語 出題比率（直近3回平均）</h3>
          ${part1Ratios
            .map(
              (r) => `
            <div class="bar-chart-row">
              <span>${escHtml(r.label)}</span>
              <div class="progress-track"><div class="progress-fill primary" style="width:${r.pct}%"></div></div>
              <strong>約${r.count}問 (${r.pct}%)</strong>
            </div>`
            )
            .join("")}
          <div class="info-callout">
            🎯 <strong>攻略ポイント：</strong> 大問1の目標は<strong>12分以内・14/18問以上</strong>。No.1〜15は大学中級レベルの単一語彙（動詞5・名詞5・形容詞/副詞5）、No.16〜18は句動詞・イディオムが出題されます。
          </div>
        </div>

        <div class="card" style="margin-bottom:0;">
          <h3>⏱️ 筆記${totalMins}分 合格者の黄金時間配分モデル</h3>
          <div class="timeline-bar">
            ${timeAlloc
              .map((t, i) => {
                const w = Math.max(6, Math.round((Number(t.minutes || 10) / totalMins) * 100));
                const shortSec = String(t.section || "").replace(/（.*?）/g, "");
                return `<div class="timeline-seg" style="width:${w}%;background:${segColors[i % segColors.length]};">${escHtml(shortSec)}<br>${t.minutes}分</div>`;
              })
              .join("")}
          </div>
          <ul style="margin:10px 0 0;padding-left:20px;font-size:0.85rem;">
            ${timeAlloc.map((t) => `<li><strong>${escHtml(t.section)}（${t.minutes}分）：</strong>${escHtml(t.tip || "")}</li>`).join("")}
          </ul>
        </div>
      </div>

      <div class="writing-layout" style="margin-bottom:18px;">
        <div class="card" style="margin-bottom:0;">
          <h3>✍️ ${escHtml(sumTpl.title || "大問4（英文要約 60〜70語）攻略テンプレート")}</h3>
          <div class="explanation-box" style="margin-top:0;">
            ${(sumTpl.steps || [])
              .map((st) => `<p class="clickable-speech" data-speak-ja="${escHtml(st)}" style="margin:0 0 8px;">${escHtml(st)}</p>`)
              .join("")}
          </div>
          ${
            (sumTpl.paraphrase_tips || []).length
              ? `<ul style="margin:10px 0 0;padding-left:20px;font-size:0.84rem;color:var(--text-muted);">
                  ${sumTpl.paraphrase_tips.map((p) => `<li>${escHtml(p)}</li>`).join("")}
                </ul>`
              : ""
          }
        </div>

        <div class="card" style="margin-bottom:0;">
          <h3>✍️ ${escHtml(essTpl.title || "大問5（意見論述 120〜150語）攻略テンプレート")}</h3>
          <div class="explanation-box" style="margin-top:0;">
            ${(essTpl.steps || [])
              .map((st) => `<p class="clickable-speech" data-speak-ja="${escHtml(st)}" style="margin:0 0 8px;">${escHtml(st)}</p>`)
              .join("")}
          </div>
          ${
            (essTpl.score_boosters || []).length
              ? `<ul style="margin:10px 0 0;padding-left:20px;font-size:0.84rem;color:var(--text-muted);">
                  ${essTpl.score_boosters.map((p) => `<li>${escHtml(p)}</li>`).join("")}
                </ul>`
              : ""
          }
        </div>
      </div>

      <div class="card">
        <h3>🗓️ 目標受験日まで（残り約 ${days}日 / ${weeks}週間）全30回消化スケジュール提案</h3>
        <div class="roadmap-grid" style="grid-template-columns:repeat(${Math.min(4, planPhases.length)}, minmax(0, 1fr));">
          ${planPhases
            .map(
              (ph, i) => `
            <div class="roadmap-phase" style="border-top-color:${phaseColors[i % phaseColors.length]};">
              <span class="tag-chip accent">${escHtml(ph.phase || `Phase ${i + 1}`)}</span>
              <h4 style="margin:8px 0 4px;">${escHtml(ph.goal || "")}</h4>
              <p style="font-size:0.84rem;margin:0;">${escHtml(ph.advice || "")}</p>
            </div>`
            )
            .join("")}
        </div>
      </div>

      <div class="card">
        <h3>💡 出題傾向分析から導く CEFR B2–C1 合格の重要インサイト</h3>
        <ul style="margin:0;padding-left:20px;line-height:1.85;">
          ${allTakeaways.map((t) => `<li class="clickable-speech" data-speak-ja="${escHtml(t)}">${escHtml(t)}</li>`).join("")}
        </ul>
      </div>`;
  }

  // --------------------------------------------------------------------------
  // VIEW 5: MISTAKE NOTEBOOK
  // --------------------------------------------------------------------------
  function renderMistakeNotebook() {
    const container = $("#mistakes-container");
    if (!container) return;

    const all = state.mistakes || [];
    const unresolvedCount = all.filter((m) => !m.resolved).length;
    const resolvedCount = all.filter((m) => m.resolved).length;

    const filtered = all.filter((m) => {
      if (state.mistakeStatusFilter === "unresolved" && m.resolved) return false;
      if (state.mistakeStatusFilter === "resolved" && !m.resolved) return false;
      if (state.mistakeSectionFilter !== "all") {
        const part = m.part || m.section || "";
        if (part !== state.mistakeSectionFilter) return false;
      }
      return true;
    });

    container.innerHTML = `
      <div class="section-toolbar">
        <div class="toolbar-left">
          <h2 class="section-title">🔁 間違い直しノート ＆ 弱点特訓</h2>
          <span class="status-badge fail">未克服: ${unresolvedCount}問</span>
          <span class="status-badge completed">克服済: ${resolvedCount}問</span>
        </div>
        <div class="toolbar-right">
          <select id="mistake-part-filter" class="select-sm">
            <option value="all" ${state.mistakeSectionFilter === "all" ? "selected" : ""}>すべての大問</option>
            <option value="part1" ${state.mistakeSectionFilter === "part1" ? "selected" : ""}>大問1（短文空所 1–18）</option>
            <option value="part2" ${state.mistakeSectionFilter === "part2" ? "selected" : ""}>大問2（長文空所 19–24）</option>
            <option value="part3" ${state.mistakeSectionFilter === "part3" ? "selected" : ""}>大問3（長文内容一致 25–31）</option>
            <option value="listening_part1" ${state.mistakeSectionFilter === "listening_part1" ? "selected" : ""}>リスニング第1部（1–12）</option>
            <option value="listening_part2" ${state.mistakeSectionFilter === "listening_part2" ? "selected" : ""}>リスニング第2部（13–24）</option>
            <option value="listening_part3" ${state.mistakeSectionFilter === "listening_part3" ? "selected" : ""}>リスニング第3部（Real-Life 25–29）</option>
          </select>
          <div class="filter-pills">
            <button type="button" class="filter-pill ${state.mistakeStatusFilter === "unresolved" ? "active" : ""}" data-mstatus="unresolved">未克服のみ</button>
            <button type="button" class="filter-pill ${state.mistakeStatusFilter === "all" ? "active" : ""}" data-mstatus="all">すべて</button>
            <button type="button" class="filter-pill ${state.mistakeStatusFilter === "resolved" ? "active" : ""}" data-mstatus="resolved">克服済</button>
          </div>
        </div>
      </div>

      ${
        !filtered.length
          ? `<div class="empty-state-card">
              <div class="empty-icon">🎉</div>
              <h3>${all.length === 0 ? "まだ間違いノートの記録はありません" : "表示条件に一致する未克服問題はありません！"}</h3>
              <p>模試を受験・採点すると、間違えた問題が自動的にここへ集約され、その場で何度でも再挑戦できます。</p>
            </div>`
          : filtered
              .map((m) => {
                const retryPick = state.mistakeRetrySelections[m.mistake_id];
                const correctAns = Number(m.correct_answer || m.answer || 0);
                const revealed = retryPick != null;
                return `
                  <article class="question-card">
                    <div class="q-header">
                      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
                        <span class="exam-num-badge">${escHtml(m.exam_title || m.exam_id)}</span>
                        <span class="tag-chip accent">${escHtml(m.part_label || m.part)} No.${m.number}</span>
                        ${m.resolved ? `<span class="status-badge completed">✅ 克服済</span>` : `<span class="status-badge fail">要復習</span>`}
                      </div>
                      <button type="button" class="btn btn-xs ${m.resolved ? "btn-secondary" : "btn-emerald"}" data-resolve-mistake="${escHtml(m.mistake_id)}" data-resolved="${m.resolved ? "0" : "1"}">
                        ${m.resolved ? "未克服に戻す" : "✅ 克服済みにする"}
                      </button>
                    </div>
                    <div class="q-prompt clickable-speech" data-speak-en="${escHtml(m.prompt || "")}">${highlightBlanks(m.prompt || "")}</div>
                    <div class="choices-grid ${(m.choices || []).some((c) => String(c).length > 36) ? "single-col" : ""}">
                      ${(m.choices || [])
                        .map((ch, idx) => {
                          const num = idx + 1;
                          let cls = "";
                          if (revealed) {
                            if (num === correctAns) cls = "correct";
                            else if (num === retryPick) cls = "wrong";
                          }
                          return `<button type="button" class="choice-btn ${cls}" data-retry-mistake="${escHtml(m.mistake_id)}" data-choice="${num}">
                            <span class="choice-num">${num}</span><span>${escHtml(ch)}</span>
                          </button>`;
                        })
                        .join("")}
                    </div>
                    ${
                      revealed
                        ? `<div class="explanation-box">
                            <strong>${retryPick === correctAns ? "🎉 再挑戦で正解！ 克服済みにチェックしましょう！" : `❌ もう一度確認（正解: ${correctAns}）`}</strong>
                            ${m.translation ? `<div style="margin-top:4px;"><strong>訳：</strong>${escHtml(m.translation)}</div>` : ""}
                            ${m.evidence ? `<div class="evidence-box">根拠文: ${escHtml(m.evidence)}</div>` : ""}
                            <div class="clickable-speech" data-speak-ja="${escHtml(m.explanation || "")}" style="margin-top:4px;">${escHtml(m.explanation || "")}</div>
                            ${renderVocabChips(m.key_vocab)}
                          </div>`
                        : `<div style="margin-top:8px;font-size:0.8rem;color:var(--text-subtle);">👆 選択肢をクリックしてその場で再挑戦できます（前回回答: ${m.user_answer || "未回答"}）</div>`
                    }
                  </article>`;
              })
              .join("")
      }`;
  }

  // --------------------------------------------------------------------------
  // VIEW 6: VOCAB & IDIOM DOJO + VOICE / APP SETTINGS
  // --------------------------------------------------------------------------
  async function ensureDojoLoaded() {
    if (!state.vocabDeck.length) {
      try {
        const data = await apiJson("/api/vocab");
        state.vocabDeck = data.deck || [];
        if (data.vocab_progress) state.vocabProgress = data.vocab_progress;
      } catch {}
    }
    renderDojoView();
  }

  function getFilteredVocab() {
    const q = state.vocabSearch.trim().toLowerCase();
    return state.vocabDeck.filter((v) => {
      if (state.vocabFilterCat !== "all" && v.category !== state.vocabFilterCat) return false;
      const st = (state.vocabProgress[v.id] && state.vocabProgress[v.id].status) || "new";
      if (state.vocabFilterStatus === "unmastered" && st === "mastered") return false;
      if (state.vocabFilterStatus === "mastered" && st !== "mastered") return false;
      if (!q) return true;
      return `${v.en} ${v.ja} ${v.pos}`.toLowerCase().includes(q);
    });
  }

  function renderDojoView() {
    $$("#dojo-subtabs .subtab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.subtab === state.dojoSubtab);
    });

    const container = $("#dojo-container");
    if (!container) return;

    if (state.dojoSubtab === "flashcards") {
      renderFlashcardDojo(container);
    } else if (state.dojoSubtab === "quiz") {
      renderVocabQuiz(container);
    } else {
      renderVoiceAndAppSettings(container);
    }
  }

  function renderFlashcardDojo(container) {
    const list = getFilteredVocab();
    const masteredCnt = state.vocabDeck.filter(
      (v) => state.vocabProgress[v.id] && state.vocabProgress[v.id].status === "mastered"
    ).length;

    if (state.flashcardIndex >= list.length) state.flashcardIndex = 0;
    const item = list[state.flashcardIndex];
    const itemStatus = item ? (state.vocabProgress[item.id] && state.vocabProgress[item.id].status) || "new" : "new";

    container.innerHTML = `
      <div class="section-toolbar">
        <div class="toolbar-left">
          <select id="vocab-cat-filter" class="select-sm">
            <option value="all" ${state.vocabFilterCat === "all" ? "selected" : ""}>全カテゴリ (${state.vocabDeck.length}語)</option>
            <option value="idiom" ${state.vocabFilterCat === "idiom" ? "selected" : ""}>熟語・句動詞</option>
            <option value="vocab_verb" ${state.vocabFilterCat === "vocab_verb" ? "selected" : ""}>動詞</option>
            <option value="vocab_noun" ${state.vocabFilterCat === "vocab_noun" ? "selected" : ""}>名詞</option>
            <option value="vocab_adj_adv" ${state.vocabFilterCat === "vocab_adj_adv" ? "selected" : ""}>形容詞・副詞</option>
            <option value="reading" ${state.vocabFilterCat === "reading" ? "selected" : ""}>長文重要語</option>
            <option value="listening" ${state.vocabFilterCat === "listening" ? "selected" : ""}>リスニング重要語</option>
            <option value="writing_expr" ${state.vocabFilterCat === "writing_expr" ? "selected" : ""}>英作文表現</option>
          </select>
          <select id="vocab-status-filter" class="select-sm">
            <option value="all" ${state.vocabFilterStatus === "all" ? "selected" : ""}>すべて表示</option>
            <option value="unmastered" ${state.vocabFilterStatus === "unmastered" ? "selected" : ""}>未習得のみ</option>
            <option value="mastered" ${state.vocabFilterStatus === "mastered" ? "selected" : ""}>習得済のみ</option>
          </select>
          <input type="search" id="vocab-search-input" class="search-input" placeholder="英単語・日本語で検索..." value="${escHtml(state.vocabSearch)}">
        </div>
        <span class="status-badge completed">習得済: ${masteredCnt} / ${state.vocabDeck.length} 語</span>
      </div>

      ${
        !item
          ? `<div class="empty-state-card"><h3>該当する語彙カードがありません</h3><p>フィルタを「すべて表示」に戻すか、模試データが読み込まれているかご確認ください。</p></div>`
          : `<div class="flashcard-stage">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;font-size:0.85rem;color:var(--text-muted);">
                <span>カード ${state.flashcardIndex + 1} / ${list.length}</span>
                <span>出典: ${(item.exam_refs || []).slice(0, 4).join(", ")} ${item.frequency > 1 ? `(頻出 ${item.frequency}回)` : ""}</span>
              </div>
              <div class="flashcard" id="vocab-flashcard">
                <span class="tag-chip accent" style="margin-bottom:10px;">${escHtml(item.pos || CATEGORY_LABELS[item.category] || "語彙")}</span>
                <div class="flashcard-word">${escHtml(item.en)}</div>
                <button type="button" class="btn btn-sm btn-secondary" id="fc-speak-btn">🔊 ネイティブ発音を聴く</button>
                ${
                  state.flashcardFlipped
                    ? `<div class="flashcard-meaning">
                        <div>${escHtml(item.ja)}</div>
                        ${
                          item.example_en
                            ? `<div style="font-size:0.86rem;font-weight:500;color:var(--text-muted);margin-top:10px;font-family:var(--font-en);">${escHtml(item.example_en)}</div>`
                            : ""
                        }
                        ${
                          item.example_ja
                            ? `<div style="font-size:0.82rem;font-weight:500;color:var(--text-subtle);margin-top:3px;">${escHtml(item.example_ja)}</div>`
                            : ""
                        }
                      </div>`
                    : `<p style="font-size:0.84rem;color:var(--text-subtle);margin-top:18px;">👆 カードをクリックして意味・例文を確認</p>`
                }
              </div>

              <div style="display:flex;justify-content:space-between;gap:10px;margin-top:14px;flex-wrap:wrap;">
                <button type="button" class="btn btn-secondary" id="fc-prev-btn">← 前へ</button>
                <div style="display:flex;gap:8px;">
                  <button type="button" class="btn ${itemStatus === "learning" ? "btn-accent" : "btn-secondary"}" id="fc-learning-btn">🔁 要復習</button>
                  <button type="button" class="btn ${itemStatus === "mastered" ? "btn-emerald" : "btn-primary"}" id="fc-mastered-btn">✅ 覚えた！</button>
                </div>
                <button type="button" class="btn btn-secondary" id="fc-next-btn">次へ →</button>
              </div>
            </div>`
      }`;

    const catSel = $("#vocab-cat-filter");
    if (catSel) catSel.onchange = () => { state.vocabFilterCat = catSel.value; state.flashcardIndex = 0; state.flashcardFlipped = false; renderDojoView(); };
    const stSel = $("#vocab-status-filter");
    if (stSel) stSel.onchange = () => { state.vocabFilterStatus = stSel.value; state.flashcardIndex = 0; state.flashcardFlipped = false; renderDojoView(); };
    const srch = $("#vocab-search-input");
    if (srch) srch.oninput = () => { state.vocabSearch = srch.value; state.flashcardIndex = 0; state.flashcardFlipped = false; renderDojoView(); };

    if (item) {
      $("#vocab-flashcard").onclick = (e) => {
        if (e.target.closest("#fc-speak-btn")) return;
        state.flashcardFlipped = !state.flashcardFlipped;
        renderDojoView();
      };
      $("#fc-speak-btn").onclick = (e) => {
        e.stopPropagation();
        AudioEngine.speakText(item.en, { lang: "en", label: `単語発音: ${item.en}` });
      };
      $("#fc-prev-btn").onclick = () => {
        state.flashcardIndex = (state.flashcardIndex - 1 + list.length) % list.length;
        state.flashcardFlipped = false;
        renderDojoView();
      };
      $("#fc-next-btn").onclick = () => {
        state.flashcardIndex = (state.flashcardIndex + 1) % list.length;
        state.flashcardFlipped = false;
        renderDojoView();
      };
      $("#fc-learning-btn").onclick = () => updateVocabMastery(item.id, "learning", false, list.length);
      $("#fc-mastered-btn").onclick = () => updateVocabMastery(item.id, "mastered", true, list.length);
    }
  }

  async function updateVocabMastery(vocabId, status, isCorrect, listLen) {
    state.vocabProgress[vocabId] = {
      ...(state.vocabProgress[vocabId] || {}),
      status,
    };
    try {
      const res = await apiJson("/api/vocab/progress", {
        method: "POST",
        body: JSON.stringify({ vocab_id: vocabId, status, correct: isCorrect }),
      });
      if (res.kpi) state.kpi = res.kpi;
    } catch {}
    if (listLen > 1) {
      state.flashcardIndex = (state.flashcardIndex + 1) % listLen;
      state.flashcardFlipped = false;
    }
    renderDojoView();
  }

  function startNewVocabQuiz() {
    const pool = state.vocabDeck.length >= 4 ? [...state.vocabDeck] : [];
    if (pool.length < 4) {
      state.quizState = null;
      return;
    }
    // Prioritize unmastered words
    pool.sort((a, b) => {
      const sa = (state.vocabProgress[a.id] && state.vocabProgress[a.id].status === "mastered") ? 1 : 0;
      const sb = (state.vocabProgress[b.id] && state.vocabProgress[b.id].status === "mastered") ? 1 : 0;
      return sa - sb + (Math.random() - 0.5);
    });
    const picked = pool.slice(0, Math.min(10, pool.length));
    const questions = picked.map((target) => {
      const distractors = state.vocabDeck
        .filter((x) => x.id !== target.id && x.ja !== target.ja)
        .sort(() => Math.random() - 0.5)
        .slice(0, 3);
      const options = [target, ...distractors].sort(() => Math.random() - 0.5);
      return { target, options, pickedId: null };
    });
    state.quizState = { index: 0, score: 0, questions };
  }

  function renderVocabQuiz(container) {
    if (!state.quizState) startNewVocabQuiz();
    const qs = state.quizState;
    if (!qs) {
      container.innerHTML = `<div class="empty-state-card"><h3>4択クイズには4語以上の語彙データが必要です</h3></div>`;
      return;
    }

    if (qs.index >= qs.questions.length) {
      container.innerHTML = `
        <div class="empty-state-card">
          <div class="empty-icon">🏆</div>
          <h3>語彙スピードクイズ完了！</h3>
          <p style="font-size:1.35rem;font-weight:900;color:var(--primary);">${qs.score} / ${qs.questions.length} 問正解</p>
          <button type="button" class="btn btn-primary" id="quiz-restart-btn">⚡ 次の10問に挑戦する</button>
        </div>`;
      $("#quiz-restart-btn").onclick = () => {
        startNewVocabQuiz();
        renderDojoView();
      };
      return;
    }

    const cur = qs.questions[qs.index];
    const answered = cur.pickedId !== null;
    container.innerHTML = `
      <div class="flashcard-stage">
        <div class="card">
          <div class="q-header">
            <span class="tag-chip accent">第 ${qs.index + 1} / ${qs.questions.length} 問</span>
            <span class="status-badge completed">正解数: ${qs.score}</span>
          </div>
          <div style="text-align:center;padding:14px 0 18px;">
            <div class="flashcard-word">${escHtml(cur.target.en)}</div>
            <button type="button" class="btn btn-xs btn-secondary" id="quiz-speak-btn">🔊 発音を聴く</button>
          </div>
          <div class="choices-grid single-col">
            ${cur.options
              .map((opt, i) => {
                let cls = "";
                if (answered) {
                  if (opt.id === cur.target.id) cls = "correct";
                  else if (opt.id === cur.pickedId) cls = "wrong";
                }
                return `<button type="button" class="choice-btn ${cls}" data-quiz-opt="${escHtml(opt.id)}" ${answered ? "disabled" : ""}>
                  <span class="choice-num">${i + 1}</span><span>${escHtml(opt.ja)}</span>
                </button>`;
              })
              .join("")}
          </div>
          ${
            answered
              ? `<div style="margin-top:14px;display:flex;justify-content:space-between;align-items:center;">
                  <strong>${cur.pickedId === cur.target.id ? "✅ 正解！" : `❌ 正解は「${escHtml(cur.target.ja)}」`}</strong>
                  <button type="button" class="btn btn-primary btn-sm" id="quiz-next-btn">${qs.index + 1 < qs.questions.length ? "次の問題 →" : "結果を見る"}</button>
                </div>`
              : ""
          }
        </div>
      </div>`;

    $("#quiz-speak-btn").onclick = () => AudioEngine.speakText(cur.target.en, { lang: "en" });
    $$("[data-quiz-opt]").forEach((btn) => {
      btn.onclick = async () => {
        const picked = btn.dataset.quizOpt;
        cur.pickedId = picked;
        const ok = picked === cur.target.id;
        if (ok) qs.score += 1;
        AudioEngine.speakText(cur.target.en, { lang: "en" });
        try {
          await apiJson("/api/vocab/progress", {
            method: "POST",
            body: JSON.stringify({
              vocab_id: cur.target.id,
              status: ok ? "mastered" : "learning",
              correct: ok,
            }),
          });
          state.vocabProgress[cur.target.id] = { status: ok ? "mastered" : "learning" };
        } catch {}
        renderDojoView();
      };
    });
    const nextBtn = $("#quiz-next-btn");
    if (nextBtn) {
      nextBtn.onclick = () => {
        qs.index += 1;
        renderDojoView();
      };
    }
  }

  function renderVoiceAndAppSettings(container) {
    const tts = state.ttsStatus || {};
    const enVoices = (tts.en_voices && tts.en_voices.length && tts.en_voices) || [
      { id: "en-US-AvaMultilingualNeural", label: "Ava (US 女性・Multilingual 推奨)" },
      { id: "en-US-AndrewMultilingualNeural", label: "Andrew (US 男性・Multilingual 推奨)" },
      { id: "en-US-BrianMultilingualNeural", label: "Brian (US ナレーター・Multilingual 推奨)" },
      { id: "en-US-JennyNeural", label: "Jenny (US 女性)" },
      { id: "en-US-GuyNeural", label: "Guy (US 男性)" },
      { id: "en-US-AriaNeural", label: "Aria (US 女性)" },
      { id: "en-GB-SoniaNeural", label: "Sonia (UK 女性)" },
      { id: "en-GB-RyanNeural", label: "Ryan (UK 男性)" },
      { id: "en-AU-NatashaNeural", label: "Natasha (AU 女性)" },
      { id: "en-AU-WilliamNeural", label: "William (AU 男性)" },
    ];
    const jaVoices = (tts.ja_voices && tts.ja_voices.length && tts.ja_voices) || [
      { id: "ja-JP-NanamiNeural", label: "Nanami（女性・標準推奨）" },
      { id: "ja-JP-KeitaNeural", label: "Keita（男性）" },
      { id: "ja-JP-AoiNeural", label: "Aoi（女性・落ち着いた声）" },
      { id: "ja-JP-DaichiNeural", label: "Daichi（男性・明瞭）" },
      { id: "ja-JP-MayuNeural", label: "Mayu（女性・明るい）" },
      { id: "ja-JP-NaokiNeural", label: "Naoki（男性・ナレーション）" },
      { id: "ja-JP-ShioriNeural", label: "Shiori（女性・柔らか）" },
    ];

    const voiceOpts = (list, selected) =>
      list
        .map((v) => `<option value="${escHtml(v.id)}" ${v.id === selected ? "selected" : ""}>${escHtml(v.label || v.name || v.id)}</option>`)
        .join("");

    container.innerHTML = `
      <div class="card" style="border-left:5px solid ${tts.neural_available ? "var(--emerald)" : "var(--accent)"};">
        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
          <div>
            <h3 style="margin-bottom:4px;">${tts.neural_available ? "✨ AIニューラル音声パック（edge-tts）有効" : "🔊 ブラウザ標準ネイティブ音声モード（edge-tts未導入）"}</h3>
            <p style="margin:0;font-size:0.86rem;color:var(--text-muted);">
              ${
                tts.neural_available
                  ? `英語10種＋日本語7種の超自然AI音声でリスニング男女対話・MP3保存・日英解説音読が利用可能です（キャッシュ: ${tts.cache_files || 0}件）。`
                  : "現在はブラウザ標準のネイティブ英語/日本語音声で自動再生します。付属の setup_neural_voice_windows.bat / setup_neural_voice_mac.command を実行すると、さらに自然なAI男女対話音声＆MP3保存が有効になります。"
              }
            </p>
          </div>
          ${tts.neural_available ? `<button type="button" class="btn btn-sm btn-secondary" id="btn-clear-tts-cache">🗑️ 音声キャッシュを削除</button>` : ""}
        </div>
      </div>

      <div class="settings-grid">
        <div class="card">
          <h3>🎙️ リスニング・音読 話者設定</h3>
          <div class="form-grid">
            <label class="form-field">音声エンジン
              <select id="set-voice-engine" class="select-md">
                <option value="auto" ${state.settings.voice_engine === "auto" ? "selected" : ""}>自動（AIニューラル優先 → ブラウザ標準）</option>
                <option value="neural" ${state.settings.voice_engine === "neural" ? "selected" : ""}>AIニューラル音声のみ（edge-tts）</option>
                <option value="browser" ${state.settings.voice_engine === "browser" ? "selected" : ""}>ブラウザ標準音声のみ（オフライン可）</option>
              </select>
            </label>
            <label class="form-field">英語 女性話者（対話 W / 例文）
              <select id="set-en-female" class="select-md">${voiceOpts(enVoices, state.settings.en_female_voice)}</select>
            </label>
            <label class="form-field">英語 男性話者（対話 M / モノローグ）
              <select id="set-en-male" class="select-md">${voiceOpts(enVoices, state.settings.en_male_voice)}</select>
            </label>
            <label class="form-field">英語 ナレーター（Number X / Question）
              <select id="set-en-narrator" class="select-md">${voiceOpts(enVoices, state.settings.en_narrator_voice)}</select>
            </label>
            <label class="form-field">日本語話者（解説クリック音読）
              <select id="set-ja-voice" class="select-md">${voiceOpts(jaVoices, state.settings.ja_voice)}</select>
            </label>
          </div>
        </div>

        <div class="card">
          <h3>⚙️ 再生速度・クリック音読<span class="redistribution-only">・Word印刷既定</span></h3>
          <div class="form-grid">
            <label class="form-field">英語 話速：<strong id="set-en-rate-val">${Number(state.settings.speech_rate).toFixed(2)}x</strong>
              <input type="range" id="set-en-rate" min="0.75" max="1.25" step="0.05" value="${state.settings.speech_rate}">
            </label>
            <label class="form-field">日本語 話速：<strong id="set-ja-rate-val">${Number(state.settings.ja_speech_rate).toFixed(2)}x</strong>
              <input type="range" id="set-ja-rate" min="0.80" max="1.40" step="0.05" value="${state.settings.ja_speech_rate}">
            </label>
            <label class="toggle-chip">
              <input type="checkbox" id="set-click-read" ${state.settings.click_to_read ? "checked" : ""}>
              <span>解説・英文のクリック音読を有効にする</span>
            </label>
            <label class="toggle-chip">
              <input type="checkbox" id="set-bilingual" ${state.settings.bilingual_speech ? "checked" : ""}>
              <span>日英混在の解説をバイリンガル自動切替で読む</span>
            </label>
            <label class="form-field redistribution-only">Word出力 既定UDフォント
              <select id="set-docx-font" class="select-md">
                <option value="biz_udpgothic" ${state.settings.docx_font === "biz_udpgothic" ? "selected" : ""}>BIZ UDPゴシック</option>
                <option value="ud_kyokasho" ${state.settings.docx_font === "ud_kyokasho" ? "selected" : ""}>UDデジタル教科書体 NK-R</option>
                <option value="biz_udgothic" ${state.settings.docx_font === "biz_udgothic" ? "selected" : ""}>BIZ UDゴシック</option>
              </select>
            </label>
            <label class="form-field redistribution-only">Word出力 既定A3向き
              <select id="set-docx-ori" class="select-md">
                <option value="portrait" ${state.settings.docx_orientation === "portrait" ? "selected" : ""}>A3縦・2段組</option>
                <option value="landscape" ${state.settings.docx_orientation === "landscape" ? "selected" : ""}>A3横・2段組</option>
              </select>
            </label>
          </div>
          <div style="margin-top:14px;display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-primary btn-sm" id="btn-save-settings">💾 設定を保存</button>
            <button type="button" class="btn btn-secondary btn-sm" id="btn-test-en-f">🔊 テスト(EN女)</button>
            <button type="button" class="btn btn-secondary btn-sm" id="btn-test-en-m">🔊 テスト(EN男)</button>
            <button type="button" class="btn btn-secondary btn-sm" id="btn-test-bilingual">🔊 テスト(日英)</button>
          </div>
        </div>
      </div>`;

    const enRate = $("#set-en-rate");
    const jaRate = $("#set-ja-rate");
    enRate.oninput = () => ($("#set-en-rate-val").textContent = `${Number(enRate.value).toFixed(2)}x`);
    jaRate.oninput = () => ($("#set-ja-rate-val").textContent = `${Number(jaRate.value).toFixed(2)}x`);

    const collectSettings = () => ({
      voice_engine: $("#set-voice-engine").value,
      en_female_voice: $("#set-en-female").value,
      en_male_voice: $("#set-en-male").value,
      en_narrator_voice: $("#set-en-narrator").value,
      ja_voice: $("#set-ja-voice").value,
      speech_rate: parseFloat(enRate.value),
      ja_speech_rate: parseFloat(jaRate.value),
      click_to_read: $("#set-click-read").checked,
      bilingual_speech: $("#set-bilingual").checked,
      docx_font: $("#set-docx-font")?.value || state.settings.docx_font || "biz_udpgothic",
      docx_orientation: $("#set-docx-ori")?.value || state.settings.docx_orientation || "portrait",
    });

    $("#btn-save-settings").onclick = () => saveSettingsPatch(collectSettings());
    $("#btn-test-en-f").onclick = async () => {
      await saveSettingsPatch(collectSettings(), true);
      AudioEngine.speakText("Excuse me, could you tell me where the community library is located?", { lang: "en", gender: "F", label: "英語テスト(女性)" });
    };
    $("#btn-test-en-m").onclick = async () => {
      await saveSettingsPatch(collectSettings(), true);
      AudioEngine.speakText("Sure! Go straight down this street and turn left at the next traffic light.", { lang: "en", gender: "M", label: "英語テスト(男性)" });
    };
    $("#btn-test-bilingual").onclick = async () => {
      await saveSettingsPatch(collectSettings(), true);
      AudioEngine.speakText("expand は「拡張する」という意味です。The museum plans to expand its exhibition space. のように使います。", { lang: "ja", bilingual: true, label: "日英バイリンガルテスト" });
    };

    const clearBtn = $("#btn-clear-tts-cache");
    if (clearBtn) {
      clearBtn.onclick = async () => {
        try {
          await apiJson("/api/tts/clear-cache", { method: "POST", body: "{}" });
          state.ttsStatus.cache_files = 0;
          showToast("音声キャッシュを削除しました", "success");
          renderDojoView();
        } catch (err) {
          showToast(`キャッシュ削除失敗: ${err.message}`, "error");
        }
      };
    }
  }

  // --------------------------------------------------------------------------
  // Word (.docx) Export Helpers
  // --------------------------------------------------------------------------
  function triggerDocxDownload(examId, exportType, fontKey, orientation) {
    if (isProtectedMode()) {
      showToast("配布保護モードではWord出力・印刷機能は無効化されています。", "warn", 3800);
      return;
    }
    const params = new URLSearchParams({
      type: exportType || "question",
      font: fontKey || state.settings.docx_font || "biz_udpgothic",
      orientation: orientation || state.settings.docx_orientation || "portrait",
    });
    showToast("Word (.docx) ファイルを生成してダウンロードしています...", "info", 2800);
    window.location.href = `/api/export/docx/${encodeURIComponent(examId)}?${params.toString()}`;
  }

  function openDocxModal(examId) {
    if (isProtectedMode()) {
      showToast("配布保護モードではWord出力・印刷機能は無効化されています。", "warn", 3800);
      return;
    }
    const ex = state.exams.find((e) => e.exam_id === examId);
    state.docxModalExamId = examId;
    $("#docx-modal-exam-label").textContent = `対象模試：${ex ? ex.title : examId}`;
    $("#modal-docx-font").value = state.settings.docx_font || "biz_udpgothic";
    $("#modal-docx-orientation").value = state.settings.docx_orientation || "portrait";
    $("#docx-modal").classList.remove("hidden");
  }

  // --------------------------------------------------------------------------
  // License Auth, Watermark, Anti-Copy & In-App License Manager UI
  // --------------------------------------------------------------------------
  const LICENSE_REASON_META = {
    NOT_ACTIVATED: { badge: "🔑 初回ライセンス認証が必要です", title: "ライセンス認証が必要です" },
    EXPIRED: { badge: "⏰ 利用期限が終了しています", title: "ライセンスの利用期限が終了しました" },
    BUILD_EXPIRED: { badge: "📅 配布版の有効期限が終了しています", title: "この配布版の有効期限が終了しました" },
    MACHINE_MISMATCH: { badge: "💻 端末IDが一致しません（別PCロック）", title: "別のPCにロックされたライセンスです" },
    CLOCK_ROLLBACK: { badge: "🕒 PC時計の巻き戻しを検知しました", title: "システム日時の異常を検知しました" },
    LAUNCH_LIMIT_EXCEEDED: { badge: "🔢 起動回数の上限に達しました", title: "起動回数の上限に達しました" },
    COPIED_OR_TAMPERED: { badge: "🛡️ コピーまたは改ざんを検知しました", title: "ライセンスデータの不整合を検知しました" },
    REVOKED: { badge: "🚫 このライセンスは無効化されています", title: "このライセンスは失効しています" },
    INVALID_SIGNATURE: { badge: "⚠️ ライセンスキーの署名が無効です", title: "無効なライセンスキーです" },
  };

  const LICENSE_PLAN_LABELS = {
    student: "個人・生徒 (student)",
    school: "学校・塾 (school)",
    trial: "体験版 (trial)",
    master: "管理者・無制限 (master)",
    standard: "標準 (standard)",
  };

  function isProtectedMode() {
    return Boolean(state.license && state.license.protectedMode);
  }

  function isLicenseLocked() {
    return Boolean(state.license && state.license.protectedMode && !state.license.authorized);
  }

  function isAntiCopyActive() {
    return Boolean(state.license && state.license.antiCopyUi);
  }

  function isEditableElement(target) {
    if (!target || typeof target.closest !== "function") return false;
    return Boolean(target.closest("input, textarea"));
  }

  function escXml(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&apos;");
  }

  function formatIssuedEpoch(val) {
    if (!val) return "-";
    try {
      const d = typeof val === "number" ? new Date(val * 1000) : new Date(val);
      if (Number.isNaN(d.getTime())) return String(val);
      const y = d.getFullYear();
      const m = String(d.getMonth() + 1).padStart(2, "0");
      const day = String(d.getDate()).padStart(2, "0");
      const hh = String(d.getHours()).padStart(2, "0");
      const mm = String(d.getMinutes()).padStart(2, "0");
      return `${y}-${m}-${day} ${hh}:${mm}`;
    } catch {
      return String(val);
    }
  }

  function applyLicenseState(lic) {
    if (lic && typeof lic === "object") {
      state.license = { ...lic };
    }
    const protectedOn = isProtectedMode();
    const antiCopyOn = isAntiCopyActive();
    const locked = isLicenseLocked();

    document.body.classList.toggle("protected-mode", protectedOn);
    document.body.classList.toggle("protected-anti-copy", antiCopyOn);
    document.body.classList.toggle("license-locked", locked);

    if (antiCopyOn) {
      bindAntiCopyGuards();
    }

    updateLicenseHeaderButton();
    renderLicenseLockOverlay();
    renderLicenseWatermark();
    renderLicenseFooterStrip();
  }

  function updateLicenseHeaderButton() {
    const btn = $("#btn-open-license");
    if (!btn) return;
    const lic = state.license;
    btn.classList.remove("is-dev", "is-authorized", "is-locked");

    if (!lic || !lic.protectedMode) {
      btn.textContent = "🔐 ライセンス発行";
      btn.classList.add("is-dev");
      btn.title = lic && lic.machineId
        ? `開発・管理者モード（端末ID: ${lic.machineId}）— キー発行・検証・履歴管理`
        : "開発・管理者モード — ライセンスキー発行・検証・履歴管理";
      return;
    }

    if (lic.authorized) {
      btn.textContent = "🔐 認証済";
      btn.classList.add("is-authorized");
      const detail = lic.license || {};
      const who = detail.licensee || "認証済ユーザー";
      const rem = lic.daysRemaining != null ? ` / 残り${lic.daysRemaining}日` : "";
      btn.title = `正規ライセンス認証済（${who}${rem}）— クリックで状態確認`;
    } else {
      btn.textContent = "🔒 要認証";
      btn.classList.add("is-locked");
      btn.title = lic.message || "ライセンス認証が必要です";
    }
  }

  function renderLicenseLockOverlay() {
    const overlay = $("#license-lock-overlay");
    if (!overlay) return;
    const locked = isLicenseLocked();
    overlay.classList.toggle("hidden", !locked);
    if (!locked) return;

    const lic = state.license || {};
    const meta = LICENSE_REASON_META[lic.reasonCode] || {
      badge: "🔒 ライセンス認証が必要です",
      title: "ライセンス認証が必要です",
    };

    const badgeEl = $("#license-lock-badge");
    const titleEl = $("#license-lock-title");
    const msgEl = $("#license-lock-message");
    const midEl = $("#license-lock-machine-id");
    const errEl = $("#license-lock-error");

    if (badgeEl) badgeEl.textContent = meta.badge;
    if (titleEl) titleEl.textContent = meta.title;
    if (msgEl) {
      msgEl.textContent =
        lic.message || "発行されたライセンスキー（EB21.〜）を入力してアクティベーションしてください。";
    }
    if (midEl) midEl.textContent = lic.machineId || "PC-UNKNOWN";
    if (errEl) {
      errEl.textContent = "";
      errEl.classList.add("hidden");
    }

    // Close any open non-lock modals cleanly while locked
    $("#license-modal")?.classList.add("hidden");
    $("#docx-modal")?.classList.add("hidden");
  }

  function buildWatermarkSvgUrl(text) {
    const theme = document.documentElement.getAttribute("data-theme") || "light";
    const isDark = theme === "dark";
    const fill = isDark ? "#f1f5f9" : "#1b2432";
    const opacity = isDark ? "0.085" : "0.065";
    const clean = String(text || "").trim();
    const width = Math.max(360, Math.min(640, clean.length * 10 + 110));
    const height = 220;
    const cx = Math.round(width / 2);
    const cy = Math.round(height / 2);
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><g transform="translate(${cx} ${cy}) rotate(-24)"><text x="0" y="0" text-anchor="middle" dominant-baseline="middle" fill="${fill}" fill-opacity="${opacity}" font-family="BIZ UDPGothic, Hiragino Sans, Yu Gothic UI, Meiryo, sans-serif" font-size="13" font-weight="700" letter-spacing="0.8">${escXml(clean)}</text></g></svg>`;
    return `url("data:image/svg+xml,${encodeURIComponent(svg)}")`;
  }

  function renderLicenseWatermark() {
    const lic = state.license;
    const shouldShow = Boolean(lic && lic.watermark && lic.watermarkText);

    if (!shouldShow) {
      if (state.watermarkObserver) {
        state.watermarkObserver.disconnect();
        state.watermarkObserver = null;
      }
      const existing = $("#license-watermark-layer");
      if (existing) {
        existing.classList.add("hidden");
        existing.style.backgroundImage = "";
      }
      return;
    }

    const ensureLayer = () => {
      let layer = $("#license-watermark-layer");
      if (!layer) {
        layer = document.createElement("div");
        layer.id = "license-watermark-layer";
        layer.setAttribute("aria-hidden", "true");
        document.body.appendChild(layer);
      }
      layer.classList.remove("hidden");
      layer.style.position = "fixed";
      layer.style.inset = "0";
      layer.style.pointerEvents = "none";
      layer.style.zIndex = "9998";
      layer.style.overflow = "hidden";
      layer.style.backgroundRepeat = "repeat";
      layer.style.backgroundImage = buildWatermarkSvgUrl(lic.watermarkText);
    };

    ensureLayer();

    if (!state.watermarkObserver && typeof MutationObserver !== "undefined") {
      state.watermarkObserver = new MutationObserver(() => {
        if (state.license && state.license.watermark && state.license.watermarkText) {
          const el = $("#license-watermark-layer");
          if (!el || el.classList.contains("hidden") || !el.style.backgroundImage) {
            ensureLayer();
          }
        }
      });
      state.watermarkObserver.observe(document.body, { childList: true });
    }
  }

  function renderLicenseFooterStrip() {
    const strip = $("#license-footer-strip");
    if (!strip) return;
    const lic = state.license;
    if (!lic || !lic.protectedMode || !lic.authorized) {
      strip.classList.add("hidden");
      strip.innerHTML = "";
      return;
    }

    const detail = lic.license || {};
    const licensee = detail.licensee || "認証済ユーザー";
    const lid = detail.licenseId || detail.license_id || "-";
    const daysTxt =
      lic.daysRemaining != null
        ? `有効期限まで 残り <strong>${lic.daysRemaining}日</strong>${detail.expiresAt || detail.expires_at ? `（${escHtml(detail.expiresAt || detail.expires_at)}）` : ""}`
        : "有効期限: <strong>無期限</strong>";
    const launchesTxt =
      lic.launchesRemaining != null
        ? ` ・ 起動回数: 残り <strong>${lic.launchesRemaining}回</strong>`
        : "";
    const buildTxt = lic.buildExpiresAt ? ` ・ 配布版期限: ${escHtml(lic.buildExpiresAt)}` : "";

    strip.innerHTML = `
      <div>🔐 認証済利用者: <strong>${escHtml(licensee)}</strong> <code>${escHtml(lid)}</code> ・ 端末: <code>${escHtml(lic.machineId || "-")}</code></div>
      <div>${daysTxt}${launchesTxt}${buildTxt}</div>
    `;
    strip.classList.remove("hidden");
  }

  function bindAntiCopyGuards() {
    if (state.antiCopyBound) return;
    state.antiCopyBound = true;

    document.addEventListener(
      "contextmenu",
      (e) => {
        if (!isAntiCopyActive()) return;
        e.preventDefault();
      },
      true
    );

    document.addEventListener(
      "keydown",
      (e) => {
        if (!isAntiCopyActive()) return;
        const key = (e.key || "").toLowerCase();
        const ctrl = e.ctrlKey || e.metaKey;

        // Block Save, View Source, Print
        if (ctrl && (key === "s" || key === "u" || key === "p")) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        // Block DevTools shortcuts
        if (e.key === "F12" || (ctrl && e.shiftKey && (key === "i" || key === "j" || key === "c"))) {
          e.preventDefault();
          e.stopPropagation();
          return;
        }
        // Block Copy shortcut outside <input>/<textarea>
        if (ctrl && key === "c" && !isEditableElement(e.target)) {
          e.preventDefault();
          e.stopPropagation();
        }
      },
      true
    );

    ["copy", "cut", "dragstart"].forEach((evtName) => {
      document.addEventListener(
        evtName,
        (e) => {
          if (!isAntiCopyActive()) return;
          if (!isEditableElement(e.target)) {
            e.preventDefault();
          }
        },
        true
      );
    });
  }

  async function submitLicenseActivation(keyText, errorEl, submitBtn, onSuccess) {
    const cleaned = String(keyText || "").trim();
    if (!cleaned) {
      if (errorEl) {
        errorEl.textContent = "ライセンスキー（EB21.〜）を入力してください。";
        errorEl.classList.remove("hidden");
      }
      return;
    }

    if (errorEl) {
      errorEl.textContent = "";
      errorEl.classList.add("hidden");
    }
    const origText = submitBtn ? submitBtn.textContent : "";
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.textContent = "認証中...";
    }

    try {
      const res = await fetch("/api/license/activate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: cleaned }),
      });
      const data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
      if (!res.ok || !data.ok) {
        const msg = data.error || data.message || "ライセンス認証に失敗しました。";
        if (errorEl) {
          errorEl.textContent = `⚠️ ${msg}`;
          errorEl.classList.remove("hidden");
        } else {
          showToast(msg, "error", 4500);
        }
        return;
      }

      if (data.license) {
        applyLicenseState(data.license);
      }
      showToast("✅ ライセンスキーを認証しました！", "success", 3200);
      if (typeof onSuccess === "function") {
        await onSuccess(data);
      }
    } catch (err) {
      const msg = `通信エラーが発生しました: ${err.message || err}`;
      if (errorEl) {
        errorEl.textContent = `⚠️ ${msg}`;
        errorEl.classList.remove("hidden");
      } else {
        showToast(msg, "error", 4500);
      }
    } finally {
      if (submitBtn) {
        submitBtn.disabled = false;
        submitBtn.textContent = origText;
      }
    }
  }

  function closeLicenseModal() {
    $("#license-modal")?.classList.add("hidden");
  }

  async function openLicenseModal() {
    if (isLicenseLocked()) {
      renderLicenseLockOverlay();
      return;
    }
    const modal = $("#license-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    try {
      const res = await apiJson("/api/license/status");
      if (res && res.license) {
        applyLicenseState(res.license);
      }
    } catch {
      // Keep current state.license if status endpoint is unavailable
    }

    renderLicenseModal();
    if (!isProtectedMode() && state.licenseModalTab === "log" && !state.licenseLogLoaded) {
      loadLicenseLog();
    }
  }

  async function loadLicenseLog() {
    if (isProtectedMode()) return;
    state.licenseLogLoading = true;
    renderLicenseModal();
    try {
      const res = await apiJson("/api/license/log");
      state.licenseLogItems = Array.isArray(res.items) ? res.items : [];
      state.licenseLogLoaded = true;
    } catch (err) {
      showToast(`発行履歴の読み込みに失敗しました: ${err.message}`, "error");
    } finally {
      state.licenseLogLoading = false;
      renderLicenseModal();
    }
  }

  function renderPayloadSummaryHtml(payload) {
    if (!payload) return "";
    const lid = payload.license_id || payload.licenseId || "-";
    const licensee = payload.licensee || "-";
    const plan = LICENSE_PLAN_LABELS[payload.plan] || payload.plan || "-";
    const exp = payload.expires_at || payload.expiresAt || "無期限";
    const trial = payload.trial_days || payload.trialDays ? `初回起動から ${payload.trial_days || payload.trialDays}日間` : "指定なし";
    const maxL = payload.max_launches || payload.maxLaunches ? `${payload.max_launches || payload.maxLaunches}回` : "無制限";
    let pcLock = "ロックなし（共有PC向け）";
    if (payload.machine_id || payload.machineId) {
      pcLock = `特定PC指定 (${payload.machine_id || payload.machineId})`;
    } else if (payload.bind_first_pc || payload.machineLocked) {
      pcLock = "初回認証PCへ自動ロック";
    }
    const wm = payload.watermark === false ? "OFF" : "ON（透かし表示）";
    const note = payload.note ? escHtml(payload.note) : "なし";
    const issued = formatIssuedEpoch(payload.issued_at || payload.issuedAt);

    return `
      <div class="license-status-grid">
        <div class="license-kv-box"><div class="license-kv-label">利用者・団体名</div><div class="license-kv-val">${escHtml(licensee)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">ライセンスID</div><div class="license-kv-val"><code>${escHtml(lid)}</code></div></div>
        <div class="license-kv-box"><div class="license-kv-label">プラン</div><div class="license-kv-val">${escHtml(plan)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">発行日時</div><div class="license-kv-val">${escHtml(issued)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">有効期限（固定日）</div><div class="license-kv-val">${escHtml(exp)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">初回起動からの有効日数</div><div class="license-kv-val">${escHtml(trial)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">起動回数上限</div><div class="license-kv-val">${escHtml(maxL)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">PC固有ロック</div><div class="license-kv-val">${escHtml(pcLock)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">画面透かし</div><div class="license-kv-val">${escHtml(wm)}</div></div>
        <div class="license-kv-box"><div class="license-kv-label">管理メモ</div><div class="license-kv-val">${note}</div></div>
      </div>`;
  }

  function renderLicenseModal() {
    const body = $("#license-modal-body");
    const titleEl = $("#license-modal-title");
    if (!body) return;

    const lic = state.license || { protectedMode: false, authorized: true, machineId: "" };

    // ==================== PROTECTED MODE: STATUS CARD ONLY ====================
    if (lic.protectedMode) {
      if (titleEl) titleEl.textContent = "🔐 ライセンス認証状態";
      const detail = lic.license || {};
      const lid = detail.licenseId || detail.license_id || "-";
      const licensee = detail.licensee || "-";
      const plan = LICENSE_PLAN_LABELS[detail.plan] || detail.plan || "-";
      const expDate = detail.expiresAt || detail.expires_at || "無期限";
      const expText =
        lic.daysRemaining != null
          ? `${expDate}（残り ${lic.daysRemaining}日）`
          : expDate;
      const maxL = detail.maxLaunches || detail.max_launches;
      const launchText = maxL
        ? `${lic.launchesUsed || 0} / ${maxL}回（残り ${lic.launchesRemaining ?? 0}回）`
        : `${lic.launchesUsed || 0}回（上限なし）`;
      const buildExp = lic.buildExpiresAt ? lic.buildExpiresAt : "設定なし";

      body.innerHTML = `
        <div class="license-banner">
          <div class="license-banner-top">
            <strong>現在のライセンス認証状態</strong>
            <span class="license-status-badge ${lic.authorized ? "success" : "danger"}">
              ${lic.authorized ? "✅ 正規ライセンス認証済" : "🔒 未認証"}
            </span>
          </div>
          <div style="font-size:0.84rem;color:var(--text-muted);">${escHtml(lic.message || "")}</div>
        </div>

        <div class="license-status-grid">
          <div class="license-kv-box">
            <div class="license-kv-label">登録者名</div>
            <div class="license-kv-val">${escHtml(licensee)}</div>
          </div>
          <div class="license-kv-box">
            <div class="license-kv-label">ライセンスID</div>
            <div class="license-kv-val"><code>${escHtml(lid)}</code></div>
          </div>
          <div class="license-kv-box">
            <div class="license-kv-label">プラン</div>
            <div class="license-kv-val">${escHtml(plan)}</div>
          </div>
          <div class="license-kv-box">
            <div class="license-kv-label">このPCの端末ID</div>
            <div class="license-kv-val" style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
              <code>${escHtml(lic.machineId || "-")}</code>
              <button type="button" class="btn btn-xs btn-secondary" id="lic-prot-copy-mid">📋 コピー</button>
            </div>
          </div>
          <div class="license-kv-box">
            <div class="license-kv-label">有効期限 ＆ 残り日数</div>
            <div class="license-kv-val">${escHtml(expText)}</div>
          </div>
          <div class="license-kv-box">
            <div class="license-kv-label">起動回数 ＆ 残り回数</div>
            <div class="license-kv-val">${escHtml(launchText)}</div>
          </div>
          <div class="license-kv-box span-2" style="grid-column:1 / -1;">
            <div class="license-kv-label">配布版ビルド期限</div>
            <div class="license-kv-val">${escHtml(buildExp)}</div>
          </div>
        </div>

        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding-top:8px;border-top:1px solid var(--border);">
          <span style="font-size:0.8rem;color:var(--text-muted);">別のライセンスキーへ更新・切り替えを行う場合は解除してください。</span>
          <button type="button" class="btn btn-sm btn-danger" id="lic-prot-deactivate-btn">🔄 別のキーへ切り替える（登録解除）</button>
        </div>
      `;

      $("#lic-prot-copy-mid", body)?.addEventListener("click", async () => {
        const ok = await copyToClipboard(lic.machineId || "");
        showToast(ok ? "端末IDをコピーしました" : "コピーに失敗しました", ok ? "success" : "error", 2000);
      });

      $("#lic-prot-deactivate-btn", body)?.addEventListener("click", async () => {
        const confirmed = await openConfirm(
          "ライセンス登録の解除",
          `<p>現在のライセンス登録を解除し、別のライセンスキー入力画面へ切り替えますか？</p>
           <p style="font-size:0.84rem;color:var(--text-muted);">※解除後は有効なライセンスキーを再入力するまでアプリを利用できません。</p>`,
          "登録解除して切替"
        );
        if (!confirmed) return;
        try {
          const res = await apiJson("/api/license/deactivate", { method: "POST", body: "{}" });
          closeLicenseModal();
          if (res && res.license) {
            applyLicenseState(res.license);
          } else {
            await loadBootstrap();
          }
          showToast("ライセンス登録を解除しました。新しいキーを入力してください。", "info", 3500);
        } catch (err) {
          showToast(`解除に失敗しました: ${err.message}`, "error");
        }
      });
      return;
    }

    // ==================== DEV / ADMIN MODE: FULL LICENSE MANAGER ====================
    if (titleEl) titleEl.textContent = "🔐 ライセンス管理・キー発行（開発・管理者モード）";

    const defaultSecretHtml = lic.isDefaultSecret
      ? `<div class="license-warning-callout">
          <div>
            <strong>⚠️ 初期設定の秘密鍵（MASTER_SECRET）が使用されています</strong><br>
            <span>一般配布用ビルドを作成する前に、独自の秘密鍵へ変更することを強く推奨します。</span>
          </div>
          <button type="button" class="btn btn-sm btn-accent" id="lic-rotate-secret-btn">🔑 秘密鍵を新規生成</button>
        </div>`
      : "";

    const activeTab = state.licenseModalTab || "issue";
    let tabContentHtml = "";

    if (activeTab === "issue") {
      const issued = state.licenseIssuedResult;
      const issuedCardHtml = issued
        ? `<div class="license-result-card" id="lic-issued-result-card">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
              <strong>✅ EB21 ライセンスキーを発行しました</strong>
              <div style="display:flex;gap:6px;flex-wrap:wrap;">
                <button type="button" class="btn btn-sm btn-primary" id="lic-copy-issued-key">📋 キーをコピー</button>
                <button type="button" class="btn btn-sm btn-secondary" id="lic-test-activate-issued">🧪 このPCでテスト登録</button>
              </div>
            </div>
            <div class="license-key-output" id="lic-issued-key-text">${escHtml(issued.key)}</div>
            <div class="license-chip-row">
              <span class="tag-chip">ID: ${escHtml(issued.payload?.license_id || "-")}</span>
              <span class="tag-chip">利用者: ${escHtml(issued.payload?.licensee || "-")}</span>
              <span class="tag-chip">プラン: ${escHtml(issued.payload?.plan || "-")}</span>
              <span class="tag-chip">期限: ${escHtml(issued.payload?.expires_at || "無期限")}</span>
              ${issued.payload?.trial_days ? `<span class="tag-chip accent">初回から ${issued.payload.trial_days}日</span>` : ""}
              ${issued.payload?.max_launches ? `<span class="tag-chip accent">上限 ${issued.payload.max_launches}回</span>` : ""}
            </div>
          </div>`
        : "";

      tabContentHtml = `
        <form id="lic-issue-form" class="license-form-grid">
          <label class="form-field">
            <span>利用者名・学校名・団体名 *</span>
            <input type="text" id="lic-iss-licensee" class="text-input" required placeholder="例: 山田 太郎 / ○○高等学校">
          </label>
          <label class="form-field">
            <span>プラン</span>
            <select id="lic-iss-plan" class="select-md">
              <option value="student">個人・生徒 (student)</option>
              <option value="school" selected>学校・塾 (school)</option>
              <option value="trial">体験版 (trial)</option>
              <option value="master">管理者・無制限 (master)</option>
            </select>
          </label>
          <label class="form-field">
            <span>有効期限（固定日 YYYY-MM-DD・空欄で無期限）</span>
            <input type="date" id="lic-iss-expires" class="text-input">
          </label>
          <label class="form-field">
            <span>初回起動からの有効日数（N日間・空欄で指定なし）</span>
            <input type="number" id="lic-iss-trial-days" class="text-input" min="1" max="3650" placeholder="例: 30">
          </label>
          <label class="form-field">
            <span>起動回数上限（N回・空欄で無制限）</span>
            <input type="number" id="lic-iss-max-launches" class="text-input" min="1" max="99999" placeholder="例: 50">
          </label>
          <label class="form-field">
            <span>管理メモ（任意）</span>
            <input type="text" id="lic-iss-note" class="text-input" placeholder="例: 2026年度 3年A組 配布用">
          </label>

          <div class="form-field span-2">
            <span>PC固有ロック方式</span>
            <div class="license-radio-group">
              <label class="license-radio-option">
                <input type="radio" name="lic-pc-lock" value="bind_first" checked>
                <span>初回認証PCへ自動ロック（推奨：別PCへコピー不可）</span>
              </label>
              <label class="license-radio-option">
                <input type="radio" name="lic-pc-lock" value="specific">
                <span>特定PCの端末IDを指定してロック</span>
              </label>
              <div class="license-specific-mid-row hidden" id="lic-specific-mid-wrap">
                <input type="text" id="lic-iss-machine-id" class="text-input" placeholder="PC-XXXX-XXXX-XXXX">
                <button type="button" class="btn btn-xs btn-secondary" id="lic-fill-my-mid">このPCのIDを入力</button>
              </div>
              <label class="license-radio-option">
                <input type="radio" name="lic-pc-lock" value="none">
                <span>ロックなし（共有PC・複数端末向け）</span>
              </label>
            </div>
          </div>

          <div class="span-2" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
            <label class="toggle-chip">
              <input type="checkbox" id="lic-iss-watermark" checked>
              <span>画面透かし（登録者名・ID・端末ID）を表示する（推奨ON）</span>
            </label>
            <button type="submit" class="btn btn-primary" id="lic-iss-submit-btn">🔐 EB21 ライセンスキーを発行</button>
          </div>
        </form>
        ${issuedCardHtml}
      `;
    } else if (activeTab === "verify") {
      const localDetail = lic.license || null;
      tabContentHtml = `
        <div class="form-grid">
          <label class="form-field">
            <span>検証・テスト登録するライセンスキー（<code>EB21.〜</code>）</span>
            <textarea id="lic-ver-input" class="license-key-textarea" rows="3" spellcheck="false" placeholder="EB21.xxxxxxxxxxxxxxxxxxxx.yyyyyyyyyyyyyyyyyyyy">${escHtml(state.licenseVerifyInput || "")}</textarea>
          </label>
          <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
            <button type="button" class="btn btn-primary btn-sm" id="lic-ver-btn">🔍 キーを検証する</button>
            <button type="button" class="btn btn-emerald btn-sm" id="lic-ver-activate-btn">🔓 このPCにテスト登録</button>
            ${
              lic.licenseValid
                ? `<button type="button" class="btn btn-danger btn-sm" id="lic-ver-deactivate-btn">🗑️ ローカルテスト登録を解除</button>`
                : ""
            }
          </div>
          ${
            state.licenseVerifyError
              ? `<div class="license-inline-error">⚠️ ${escHtml(state.licenseVerifyError)}</div>`
              : ""
          }
          ${
            state.licenseVerifyResult
              ? `<div class="license-result-card">
                  <strong>✅ 署名検証OK — キー内容</strong>
                  ${renderPayloadSummaryHtml(state.licenseVerifyResult)}
                </div>`
              : ""
          }
          <div class="license-banner" style="margin-top:4px;">
            <div class="license-banner-top">
              <span style="font-size:0.84rem;font-weight:800;">このPCのローカルテスト登録状態</span>
              <span class="license-status-badge ${lic.licenseValid ? "success" : "info"}">
                ${lic.licenseValid ? `✅ テストキー登録済 (${escHtml(localDetail?.licenseId || localDetail?.license_id || "-")})` : "未登録（開発モードのため制限なし）"}
              </span>
            </div>
            ${
              lic.licenseValid && localDetail
                ? `<div style="font-size:0.82rem;color:var(--text-muted);">
                    登録者: <strong>${escHtml(localDetail.licensee || "-")}</strong>
                    ${lic.daysRemaining != null ? ` ・ 残り ${lic.daysRemaining}日` : " ・ 無期限"}
                    ${lic.launchesRemaining != null ? ` ・ 残り ${lic.launchesRemaining}回` : ""}
                   </div>`
                : ""
            }
          </div>
        </div>
      `;
    } else {
      // log tab
      const items = state.licenseLogItems || [];
      const rowsHtml = state.licenseLogLoading
        ? `<tr><td colspan="6" style="text-align:center;padding:20px;color:var(--text-muted);">発行履歴を読み込んでいます...</td></tr>`
        : items.length === 0
        ? `<tr><td colspan="6" style="text-align:center;padding:20px;color:var(--text-muted);">発行履歴はまだありません。「キー発行」タブからライセンスキーを作成するとここに記録されます。</td></tr>`
        : items
            .map((rec, idx) => {
              const p = rec.payload || rec;
              const keyStr = rec.key || rec.license_key || "";
              const issuedAt = rec.issued_at_iso || rec.issued_at || rec.timestamp || p.issued_at;
              const limitParts = [];
              if (p.expires_at) limitParts.push(`〜${p.expires_at}`);
              if (p.trial_days) limitParts.push(`${p.trial_days}日間`);
              if (p.max_launches) limitParts.push(`${p.max_launches}回`);
              const limits = limitParts.length ? limitParts.join(" / ") : "無期限・無制限";
              const lockTxt = p.machine_id ? p.machine_id : p.bind_first_pc ? "初回PC自動" : "なし";
              return `
                <tr>
                  <td style="white-space:nowrap;">${escHtml(formatIssuedEpoch(issuedAt))}</td>
                  <td><strong>${escHtml(p.licensee || "-")}</strong>${p.note ? `<div style="font-size:0.74rem;color:var(--text-muted);">${escHtml(p.note)}</div>` : ""}</td>
                  <td><code>${escHtml(p.license_id || "-")}</code><div style="font-size:0.74rem;color:var(--text-muted);">${escHtml(p.plan || "-")}</div></td>
                  <td>${escHtml(limits)}</td>
                  <td style="white-space:nowrap;">${escHtml(lockTxt)}</td>
                  <td>
                    <button type="button" class="btn btn-xs btn-secondary" data-copy-log-idx="${idx}" ${keyStr ? "" : "disabled"}>📋 コピー</button>
                  </td>
                </tr>`;
            })
            .join("");

      tabContentHtml = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;">
          <span style="font-size:0.84rem;color:var(--text-muted);">直近の発行履歴（最大50件・新しい順）</span>
          <button type="button" class="btn btn-xs btn-secondary" id="lic-log-refresh-btn">🔄 履歴を更新</button>
        </div>
        <div class="license-log-table-wrap">
          <table class="license-log-table">
            <thead>
              <tr>
                <th>発行日時</th>
                <th>利用者・メモ</th>
                <th>ID / プラン</th>
                <th>期限・回数</th>
                <th>PCロック</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>${rowsHtml}</tbody>
          </table>
        </div>
      `;
    }

    body.innerHTML = `
      <div class="license-banner dev-mode">
        <div class="license-banner-top">
          <span class="license-status-badge info">🛠️ 開発・管理者モード（キー不要で全機能利用可能）</span>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:0.84rem;">
            <span>このPCの端末ID:</span>
            <code style="font-family:var(--font-mono);font-weight:900;color:var(--primary);">${escHtml(lic.machineId || "-")}</code>
            <button type="button" class="btn btn-xs btn-secondary" id="lic-dev-copy-mid">📋 コピー</button>
          </div>
        </div>
      </div>

      ${defaultSecretHtml}

      <div class="license-tabs" role="tablist">
        <button type="button" class="license-tab-btn ${activeTab === "issue" ? "active" : ""}" data-lic-tab="issue">🔑 キー発行</button>
        <button type="button" class="license-tab-btn ${activeTab === "verify" ? "active" : ""}" data-lic-tab="verify">🔍 キー検証</button>
        <button type="button" class="license-tab-btn ${activeTab === "log" ? "active" : ""}" data-lic-tab="log">📜 発行履歴</button>
      </div>

      <div class="license-tab-panel">${tabContentHtml}</div>
    `;

    // Bind Dev Header & Tabs
    $("#lic-dev-copy-mid", body)?.addEventListener("click", async () => {
      const ok = await copyToClipboard(lic.machineId || "");
      showToast(ok ? "端末IDをコピーしました" : "コピーに失敗しました", ok ? "success" : "error", 2000);
    });

    $("#lic-rotate-secret-btn", body)?.addEventListener("click", async () => {
      const confirmed = await openConfirm(
        "秘密鍵（MASTER_SECRET）の新規生成",
        `<p><code>security/build_config.py</code> の <strong>MASTER_SECRET</strong> を新しいランダム秘密鍵へ更新しますか？</p>
         <p style="font-size:0.84rem;color:var(--danger);font-weight:700;">※以前の秘密鍵で発行したライセンスキーはすべて無効になります。必ず一般配布ビルド前に実行してください。</p>`,
        "秘密鍵を更新する"
      );
      if (!confirmed) return;
      try {
        const res = await apiJson("/api/license/rotate-secret", { method: "POST", body: "{}" });
        if (res && res.license) {
          applyLicenseState(res.license);
        } else {
          const stRes = await apiJson("/api/license/status");
          if (stRes && stRes.license) applyLicenseState(stRes.license);
        }
        state.licenseIssuedResult = null;
        renderLicenseModal();
        showToast(`✅ 専用秘密鍵を更新しました（${res.secret_preview || "更新済"}）`, "success", 4200);
      } catch (err) {
        showToast(`秘密鍵の更新に失敗しました: ${err.message}`, "error", 4500);
      }
    });

    $$("[data-lic-tab]", body).forEach((btn) => {
      btn.addEventListener("click", () => {
        state.licenseModalTab = btn.dataset.licTab;
        if (state.licenseModalTab === "log") {
          loadLicenseLog();
        } else {
          renderLicenseModal();
        }
      });
    });

    // Bind Tab 1: Issue
    if (activeTab === "issue") {
      const midWrap = $("#lic-specific-mid-wrap", body);
      const midInput = $("#lic-iss-machine-id", body);
      $$('input[name="lic-pc-lock"]', body).forEach((radio) => {
        radio.addEventListener("change", () => {
          const isSpec = radio.value === "specific" && radio.checked;
          if (midWrap) midWrap.classList.toggle("hidden", !isSpec);
          if (isSpec && midInput) midInput.focus();
        });
      });

      $("#lic-fill-my-mid", body)?.addEventListener("click", () => {
        if (midInput) midInput.value = lic.machineId || "";
      });

      $("#lic-issue-form", body)?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const licensee = ($("#lic-iss-licensee", body)?.value || "").trim();
        if (!licensee) {
          showToast("利用者名・学校名・団体名を入力してください", "warn");
          return;
        }
        const plan = $("#lic-iss-plan", body)?.value || "school";
        const expiresAt = ($("#lic-iss-expires", body)?.value || "").trim() || null;
        const trialRaw = ($("#lic-iss-trial-days", body)?.value || "").trim();
        const trialDays = trialRaw ? Number(trialRaw) : null;
        const maxLRaw = ($("#lic-iss-max-launches", body)?.value || "").trim();
        const maxLaunches = maxLRaw ? Number(maxLRaw) : null;
        const lockMode = $('input[name="lic-pc-lock"]:checked', body)?.value || "bind_first";
        const specificMid = ($("#lic-iss-machine-id", body)?.value || "").trim();

        if (lockMode === "specific" && !specificMid) {
          showToast("特定PCロックを選択した場合は端末IDを入力してください", "warn");
          midInput?.focus();
          return;
        }

        const payloadReq = {
          licensee,
          plan,
          expires_at: expiresAt,
          trial_days: trialDays,
          max_launches: maxLaunches,
          bind_first_pc: lockMode === "bind_first",
          machine_id: lockMode === "specific" ? specificMid : null,
          watermark: Boolean($("#lic-iss-watermark", body)?.checked),
          note: ($("#lic-iss-note", body)?.value || "").trim(),
        };

        const submitBtn = $("#lic-iss-submit-btn", body);
        if (submitBtn) submitBtn.disabled = true;
        try {
          const res = await apiJson("/api/license/issue", {
            method: "POST",
            body: JSON.stringify(payloadReq),
          });
          state.licenseIssuedResult = { key: res.key, payload: res.payload };
          state.licenseLogLoaded = false;
          showToast("✅ EB21 ライセンスキーを発行しました", "success", 2800);
          renderLicenseModal();
        } catch (err) {
          showToast(`キー発行エラー: ${err.message}`, "error", 4500);
        } finally {
          if (submitBtn) submitBtn.disabled = false;
        }
      });

      $("#lic-copy-issued-key", body)?.addEventListener("click", async () => {
        const keyStr = state.licenseIssuedResult?.key || "";
        const ok = await copyToClipboard(keyStr);
        showToast(ok ? "📋 ライセンスキーをコピーしました！" : "コピーに失敗しました", ok ? "success" : "error", 2200);
      });

      $("#lic-test-activate-issued", body)?.addEventListener("click", async () => {
        const keyStr = state.licenseIssuedResult?.key || "";
        await submitLicenseActivation(keyStr, null, $("#lic-test-activate-issued", body), async () => {
          renderLicenseModal();
        });
      });
    }

    // Bind Tab 2: Verify
    if (activeTab === "verify") {
      const inp = $("#lic-ver-input", body);
      if (inp) {
        inp.addEventListener("input", () => {
          state.licenseVerifyInput = inp.value;
        });
      }

      $("#lic-ver-btn", body)?.addEventListener("click", async () => {
        const keyStr = (inp?.value || "").trim();
        state.licenseVerifyInput = keyStr;
        state.licenseVerifyResult = null;
        state.licenseVerifyError = "";
        if (!keyStr) {
          state.licenseVerifyError = "検証する EB21.〜 キーを貼り付けてください。";
          renderLicenseModal();
          return;
        }
        try {
          const res = await apiJson("/api/license/verify", {
            method: "POST",
            body: JSON.stringify({ key: keyStr }),
          });
          state.licenseVerifyResult = res.payload || res;
          showToast("✅ 有効なライセンスキー署名を確認しました", "success", 2400);
        } catch (err) {
          state.licenseVerifyError = err.message || "検証に失敗しました。";
        }
        renderLicenseModal();
      });

      $("#lic-ver-activate-btn", body)?.addEventListener("click", async () => {
        const keyStr = (inp?.value || "").trim();
        state.licenseVerifyInput = keyStr;
        await submitLicenseActivation(keyStr, null, $("#lic-ver-activate-btn", body), async () => {
          renderLicenseModal();
        });
      });

      $("#lic-ver-deactivate-btn", body)?.addEventListener("click", async () => {
        try {
          const res = await apiJson("/api/license/deactivate", { method: "POST", body: "{}" });
          if (res && res.license) applyLicenseState(res.license);
          showToast("ローカルテスト登録を解除しました", "info", 2400);
          renderLicenseModal();
        } catch (err) {
          showToast(`解除に失敗しました: ${err.message}`, "error");
        }
      });
    }

    // Bind Tab 3: Log
    if (activeTab === "log") {
      $("#lic-log-refresh-btn", body)?.addEventListener("click", () => loadLicenseLog());
      $$("[data-copy-log-idx]", body).forEach((btn) => {
        btn.addEventListener("click", async () => {
          const idx = Number(btn.dataset.copyLogIdx);
          const rec = state.licenseLogItems[idx];
          const keyStr = rec?.key || rec?.license_key || "";
          if (!keyStr) return;
          const ok = await copyToClipboard(keyStr);
          showToast(ok ? "📋 ライセンスキーをコピーしました" : "コピーに失敗しました", ok ? "success" : "error", 2000);
        });
      });
    }
  }

  // --------------------------------------------------------------------------
  // Event Binding & Delegation
  // --------------------------------------------------------------------------
  function bindGlobalEvents() {
    // Expose tiny helper for inline buttons
    window.__mockStart = (examId) => startOrResumeExam(examId, "exam");

    // Brand Home
    $("#brand-home-btn").onclick = () => switchView("dashboard");

    // Nav Tabs
    $$(".nav-tab").forEach((btn) => {
      btn.onclick = () => switchView(btn.dataset.view);
    });

    // Header Controls
    $("#header-countdown-pill").onclick = () => {
      switchView("dashboard");
      const inp = $("#target-exam-date-input");
      if (inp) inp.focus();
    };
    $("#header-audio-stop-btn").onclick = () => AudioEngine.stop();

    $$(".segmented-mini .seg-btn").forEach((btn) => {
      btn.onclick = () => saveSettingsPatch({ font_size: btn.dataset.fontsize }, true);
    });

    $("#theme-cycle-btn").onclick = () => {
      const order = ["light", "dark", "high-contrast"];
      const next = order[(order.indexOf(state.settings.theme) + 1) % order.length];
      saveSettingsPatch({ theme: next }, true);
    };

    $("#btn-open-license")?.addEventListener("click", () => openLicenseModal());

    // Dashboard Controls
    $("#target-exam-date-input").onchange = (e) => {
      if (e.target.value) saveSettingsPatch({ target_exam_date: e.target.value });
    };
    $("#hero-strategy-cta").onclick = () => switchView("analysis");

    $$("#exam-filter-pills .filter-pill").forEach((btn) => {
      btn.onclick = () => {
        state.dashFilter = btn.dataset.filter;
        $$("#exam-filter-pills .filter-pill").forEach((b) => b.classList.toggle("active", b === btn));
        renderExamGrid();
      };
    });

    $("#exam-search-input").oninput = (e) => {
      state.dashSearch = e.target.value;
      renderExamGrid();
    };

    $("#bulk-export-zip-btn").onclick = () => {
      if (isProtectedMode()) {
        showToast("配布保護モードでは一括Word出力は無効化されています。", "warn", 3800);
        return;
      }
      const t = $("#bulk-export-type").value;
      const params = new URLSearchParams({
        type: t,
        font: state.settings.docx_font || "biz_udpgothic",
        orientation: state.settings.docx_orientation || "portrait",
      });
      showToast("全30回のA3二段Word一括ZIPを生成しています...", "info", 4500);
      window.location.href = `/api/export/docx-all?${params.toString()}`;
    };

    // Exam Grid Actions Delegation
    $("#exam-grid").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-act]");
      if (!btn) return;
      const act = btn.dataset.act;
      const id = btn.dataset.id;
      if (act === "start-exam") startOrResumeExam(id);
      else if (act === "open-review") openReviewForExam(id);
      else if (act === "open-docx") openDocxModal(id);
    });

    // Empty Exam State Quick Launch
    $("#quick-start-exam-btn").onclick = () => startOrResumeExam($("#quick-exam-select").value, "exam");
    $("#quick-start-practice-btn").onclick = () => startOrResumeExam($("#quick-exam-select").value, "practice");

    // Exam Control Bar
    $$(".mode-btn").forEach((btn) => {
      btn.onclick = () => {
        state.session.mode = btn.dataset.mode;
        state.dirty = true;
        renderExamRoom();
        showToast(state.session.mode === "exam" ? "本番モードに切り替えました" : "練習モード（即時解説・スクリプト閲覧可）に切り替えました", "info", 2200);
      };
    });

    $$(".phase-pill").forEach((btn) => {
      btn.onclick = () => {
        state.session.timer.active_phase = btn.dataset.phase;
        state.timerAlert10Fired = false;
        state.timerAlert5Fired = false;
        updateTimerDisplay();
      };
    });

    $("#timer-toggle-btn").onclick = () => {
      if (state.timerRunning) stopExamTimer();
      else startExamTimer();
    };

    $("#timer-reset-btn").onclick = () => {
      stopExamTimer();
      const phase = state.session.timer.active_phase;
      if (phase === "written") state.session.timer.written_remaining = WRITTEN_MINUTES * 60;
      else if (phase === "listening") state.session.timer.listening_remaining = LISTENING_MINUTES * 60;
      else state.session.timer.free_elapsed = 0;
      state.timerAlert10Fired = false;
      state.timerAlert5Fired = false;
      updateTimerDisplay();
    };

    $("#manual-save-btn").onclick = () => saveSessionToServer(false);
    $("#jump-nav-toggle-btn").onclick = () => $("#question-jump-drawer").classList.toggle("hidden");
    $("#jump-nav-close-btn").onclick = () => $("#question-jump-drawer").classList.add("hidden");
    $("#submit-exam-btn").onclick = () => submitCurrentExam();

    $$("#exam-section-tabs .sec-tab").forEach((btn) => {
      btn.onclick = () => {
        state.session.current_section = btn.dataset.section;
        state.dirty = true;
        renderExamRoom();
      };
    });

    $("#exam-prev-section-btn").onclick = () => {
      const idx = SECTION_ORDER.indexOf(state.session.current_section);
      if (idx > 0) {
        state.session.current_section = SECTION_ORDER[idx - 1];
        renderExamRoom();
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    };

    $("#exam-next-section-btn").onclick = () => {
      const idx = SECTION_ORDER.indexOf(state.session.current_section);
      if (idx < SECTION_ORDER.length - 1) {
        state.session.current_section = SECTION_ORDER[idx + 1];
        renderExamRoom();
        window.scrollTo({ top: 0, behavior: "smooth" });
      } else {
        submitCurrentExam();
      }
    };

    // Jump Navigator Delegation
    $("#question-jump-grid").addEventListener("click", (e) => {
      const cell = e.target.closest("[data-jump-sec]");
      if (!cell) return;
      state.session.current_section = cell.dataset.jumpSec;
      $("#question-jump-drawer").classList.add("hidden");
      renderExamRoom();
      setTimeout(() => {
        const card = $(`#qcard-${cell.dataset.jumpTarget}`);
        if (card) {
          card.classList.add("highlighted-jump");
          card.scrollIntoView({ behavior: "smooth", block: "center" });
          setTimeout(() => card.classList.remove("highlighted-jump"), 1800);
        }
      }, 60);
    });

    // Exam Section Body Delegation (choices, bookmarks, writing toggles, 3-part listening controls)
    $("#exam-section-body").addEventListener("click", async (e) => {
      const choiceBtn = e.target.closest("[data-ans-type]");
      if (choiceBtn) {
        const type = choiceBtn.dataset.ansType;
        const qnum = String(choiceBtn.dataset.qnum);
        const choice = Number(choiceBtn.dataset.choice);
        state.session[type][qnum] = choice;
        state.dirty = true;
        renderExamSection();
        updateExamProgressIndicators();
        renderQuestionJumpGrid();
        return;
      }

      const bmBtn = e.target.closest("[data-bookmark]");
      if (bmBtn) {
        toggleBookmark(bmBtn.dataset.bookmark);
        return;
      }

      const srcTransBtn = e.target.closest("[data-toggle-source-trans]");
      if (srcTransBtn) {
        state.writingShowSourceTrans = !state.writingShowSourceTrans;
        renderExamSection();
        return;
      }

      const modelBtn = e.target.closest("[data-toggle-practice-model]");
      if (modelBtn) {
        const task = modelBtn.dataset.togglePracticeModel;
        state.writingShowModel[task] = !state.writingShowModel[task];
        renderExamSection();
        return;
      }

      const preReadBtn = e.target.closest("[data-start-preread]");
      if (preReadBtn && state.activeExam) {
        const qnum = Number(preReadBtn.dataset.startPreread);
        const item = getListeningPart3(state.activeExam).find((it) => Number(it.number) === qnum);
        if (item) {
          await AudioEngine.playListeningItem(state.activeExam.exam_id, 3, item, {
            preReadSeconds: 10,
            pauseSeconds: state.session.mode === "exam" ? 2 : 1,
            rate: state.listeningSpeed,
          });
          state.listeningPlayedOnce[`L${qnum}`] = true;
          if (state.session.mode === "exam") renderExamSection();
        }
        return;
      }

      const playPsgBtn = e.target.closest("[data-play-passage]");
      if (playPsgBtn && state.activeExam) {
        const label = String(playPsgBtn.dataset.playPassage || "");
        const psg = getListeningPart2Passages(state.activeExam).find((p) => String(p.label) === label);
        if (psg) {
          await AudioEngine.playListeningItem(state.activeExam.exam_id, 2, psg, {
            pauseSeconds: state.session.mode === "exam" ? 2 : 1,
            rate: state.listeningSpeed,
          });
          state.listeningPlayedOnce[`LP-${psg.label}`] = true;
          if (state.session.mode === "exam") renderExamSection();
        }
        return;
      }

      const playP2QBtn = e.target.closest("[data-play-p2q]");
      if (playP2QBtn && state.activeExam) {
        const qnum = Number(playP2QBtn.dataset.playP2q);
        let foundQ = null;
        for (const psg of getListeningPart2Passages(state.activeExam)) {
          const hit = (psg.questions || []).find((q) => Number(q.number) === qnum);
          if (hit) {
            foundQ = hit;
            break;
          }
        }
        if (foundQ) {
          AudioEngine.speakText(`Question. Number ${foundQ.number}. ${foundQ.question || ""}`, {
            lang: "en",
            gender: "N",
            rate: state.listeningSpeed,
            label: `質問音声 No.${foundQ.number}`,
          });
        }
        return;
      }

      const playBtn = e.target.closest("[data-play-listening]");
      if (playBtn && state.activeExam) {
        const part = Number(playBtn.dataset.part);
        const qnum = Number(playBtn.dataset.playListening);
        const list = part === 3 ? getListeningPart3(state.activeExam) : getListeningPart1(state.activeExam);
        const item = list.find((it) => Number(it.number) === qnum);
        if (item) {
          await AudioEngine.playListeningItem(state.activeExam.exam_id, part, item, {
            pauseSeconds: state.session.mode === "exam" ? 2 : 1,
            rate: state.listeningSpeed,
          });
          state.listeningPlayedOnce[`L${qnum}`] = true;
          if (state.session.mode === "exam") renderExamSection();
        }
        return;
      }

      const scriptBtn = e.target.closest("[data-toggle-script]");
      if (scriptBtn) {
        const key = scriptBtn.dataset.toggleScript;
        state.listeningShowScripts[key] = !state.listeningShowScripts[key];
        renderExamSection();
        return;
      }

      const dlPsgBtn = e.target.closest("[data-dl-passage]");
      if (dlPsgBtn && state.activeExam) {
        if (isProtectedMode()) {
          showToast("配布保護モードでは音声ファイルのダウンロードは無効化されています。", "warn", 3800);
          return;
        }
        if (!state.ttsStatus.neural_available) {
          showToast("MP3保存にはAIニューラル音声（edge-tts）の導入が必要です", "warn", 4000);
          return;
        }
        const label = String(dlPsgBtn.dataset.dlPassage || "");
        const psg = getListeningPart2Passages(state.activeExam).find((p) => String(p.label) === label);
        const firstNum = psg && psg.questions && psg.questions[0] ? Number(psg.questions[0].number) : 13;
        try {
          const resp = await fetch("/api/tts/listening-item", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              exam_id: state.activeExam.exam_id,
              part: 2,
              label,
              number: firstNum,
              rate: state.listeningSpeed,
              pause_seconds: 2,
              voice_prefs: {
                female: state.settings.en_female_voice,
                male: state.settings.en_male_voice,
                narrator: state.settings.en_narrator_voice,
              },
            }),
          });
          if (!resp.ok) throw new Error("MP3生成に失敗しました");
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `${state.activeExam.exam_id}_L_Part2_Passage${label}.mp3`;
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 2000);
        } catch (err) {
          showToast(err.message, "error");
        }
        return;
      }

      const dlBtn = e.target.closest("[data-dl-listening]");
      if (dlBtn && state.activeExam) {
        if (isProtectedMode()) {
          showToast("配布保護モードでは音声ファイルのダウンロードは無効化されています。", "warn", 3800);
          return;
        }
        if (!state.ttsStatus.neural_available) {
          showToast("MP3保存にはAIニューラル音声（edge-tts）の導入が必要です", "warn", 4000);
          return;
        }
        const part = Number(dlBtn.dataset.part);
        const qnum = Number(dlBtn.dataset.dlListening);
        try {
          const resp = await fetch("/api/tts/listening-item", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              exam_id: state.activeExam.exam_id,
              part,
              number: qnum,
              rate: state.listeningSpeed,
              pause_seconds: 2,
              voice_prefs: {
                female: state.settings.en_female_voice,
                male: state.settings.en_male_voice,
                narrator: state.settings.en_narrator_voice,
              },
            }),
          });
          if (!resp.ok) throw new Error("MP3生成に失敗しました");
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement("a");
          a.href = url;
          a.download = `${state.activeExam.exam_id}_L_No${String(qnum).padStart(2, "0")}.mp3`;
          a.click();
          setTimeout(() => URL.revokeObjectURL(url), 2000);
        } catch (err) {
          showToast(err.message, "error");
        }
      }
    });

    // Review Controls
    $("#review-exam-select").onchange = (e) => loadReviewExam(e.target.value);
    $("#review-click-read-toggle").onchange = (e) => saveSettingsPatch({ click_to_read: e.target.checked }, true);
    $("#review-retake-btn").onclick = () => {
      if (state.reviewExamId) startOrResumeExam(state.reviewExamId, "exam");
    };

    $("#review-detail-panel").addEventListener("click", (e) => {
      const tabBtn = e.target.closest("[data-rev-tab]");
      if (tabBtn) {
        state.reviewSectionTab = tabBtn.dataset.revTab;
        renderReviewView();
        return;
      }
      const fltBtn = e.target.closest("[data-rev-filter]");
      if (fltBtn) {
        state.reviewFilter = fltBtn.dataset.revFilter;
        renderReviewView();
        return;
      }
      const transBtn = e.target.closest("[data-toggle-trans]");
      if (transBtn) {
        const k = transBtn.dataset.toggleTrans;
        state.reviewShowTrans[k] = !state.reviewShowTrans[k];
        renderReviewView();
        return;
      }
      const playRevPsg = e.target.closest("[data-rev-play-passage]");
      if (playRevPsg && state.reviewExamData) {
        const label = String(playRevPsg.dataset.revPlayPassage || "");
        const psg = getListeningPart2Passages(state.reviewExamData).find((p) => String(p.label) === label);
        if (psg) {
          AudioEngine.playListeningItem(state.reviewExamData.exam_id, 2, psg, {
            pauseSeconds: 1,
            rate: state.settings.speech_rate,
          });
        }
        return;
      }
      const playL = e.target.closest("[data-rev-play-listening]");
      if (playL && state.reviewExamData) {
        const part = Number(playL.dataset.part);
        const qnum = Number(playL.dataset.revPlayListening);
        const list = part === 3 ? getListeningPart3(state.reviewExamData) : getListeningPart1(state.reviewExamData);
        const item = list.find((it) => Number(it.number) === qnum);
        if (item) {
          AudioEngine.playListeningItem(state.reviewExamData.exam_id, part, item, {
            pauseSeconds: 1,
            rate: state.settings.speech_rate,
          });
        }
      }
    });

    $("#review-detail-panel").addEventListener("input", (e) => {
      const rng = e.target.closest("[data-self-task]");
      if (!rng) return;
      const task = rng.dataset.selfTask;
      const key = rng.dataset.selfKey;
      state.reviewSelfScores[task][key] = Number(rng.value);
      const sc = state.reviewSelfScores[task];
      const valEl = $(`#self-val-${task}-${key}`);
      const totEl = $(`#self-total-${task}`);
      if (valEl) valEl.textContent = String(sc[key]);
      if (totEl) totEl.textContent = `合計 ${sc.content + sc.structure + sc.vocabulary + sc.grammar} / 16点`;
    });

    // Global Click-to-Read Speech Delegation (Review, Analysis, Mistakes)
    document.body.addEventListener("click", (e) => {
      const enEl = e.target.closest("[data-speak-en]");
      if (enEl) {
        if (state.view === "review" && !state.settings.click_to_read && !enEl.classList.contains("vocab-chip")) return;
        const txt = enEl.dataset.speakEn;
        if (txt) AudioEngine.speakText(txt, { lang: "en", gender: enEl.dataset.gender || "F" });
        return;
      }
      const jaEl = e.target.closest("[data-speak-ja]");
      if (jaEl) {
        if (state.view === "review" && !state.settings.click_to_read) return;
        const txt = jaEl.dataset.speakJa;
        if (txt) AudioEngine.speakText(txt, { lang: "ja", bilingual: state.settings.bilingual_speech });
      }
    });

    // Mistakes Notebook Delegation
    $("#mistakes-container").addEventListener("change", (e) => {
      if (e.target.id === "mistake-part-filter") {
        state.mistakeSectionFilter = e.target.value;
        renderMistakeNotebook();
      }
    });

    $("#mistakes-container").addEventListener("click", async (e) => {
      const stBtn = e.target.closest("[data-mstatus]");
      if (stBtn) {
        state.mistakeStatusFilter = stBtn.dataset.mstatus;
        renderMistakeNotebook();
        return;
      }
      const retryBtn = e.target.closest("[data-retry-mistake]");
      if (retryBtn) {
        state.mistakeRetrySelections[retryBtn.dataset.retryMistake] = Number(retryBtn.dataset.choice);
        renderMistakeNotebook();
        return;
      }
      const resBtn = e.target.closest("[data-resolve-mistake]");
      if (resBtn) {
        const mid = resBtn.dataset.resolveMistake;
        const resolved = resBtn.dataset.resolved === "1";
        try {
          const res = await apiJson("/api/mistakes/resolve", {
            method: "POST",
            body: JSON.stringify({ mistake_id: mid, resolved }),
          });
          if (res.mistakes) state.mistakes = res.mistakes;
          else {
            const target = state.mistakes.find((m) => m.mistake_id === mid);
            if (target) target.resolved = resolved;
          }
          updateHeaderStats();
          renderMistakeNotebook();
          showToast(resolved ? "✅ 克服済みにマークしました！" : "未克服に戻しました", "success", 2000);
        } catch (err) {
          showToast(`更新に失敗しました: ${err.message}`, "error");
        }
      }
    });

    // Dojo Subtabs
    $$("#dojo-subtabs .subtab-btn").forEach((btn) => {
      btn.onclick = () => {
        state.dojoSubtab = btn.dataset.subtab;
        renderDojoView();
      };
    });

    // Word Export Modal
    const closeDocxModal = () => $("#docx-modal").classList.add("hidden");
    $("#docx-modal-close").onclick = closeDocxModal;
    $("#docx-modal-cancel").onclick = closeDocxModal;
    $("#docx-modal-download").onclick = () => {
      if (!state.docxModalExamId) return;
      const t = $("#modal-docx-type").value;
      const f = $("#modal-docx-font").value;
      const o = $("#modal-docx-orientation").value;
      closeDocxModal();
      triggerDocxDownload(state.docxModalExamId, t, f, o);
    };

    // License Manager Modal (closeable via close buttons, backdrop, or ESC — NEVER dismisses lock overlay!)
    $("#license-modal-close")?.addEventListener("click", closeLicenseModal);
    $("#license-modal-footer-close")?.addEventListener("click", closeLicenseModal);
    $("#license-modal")?.addEventListener("click", (e) => {
      if (e.target === $("#license-modal")) closeLicenseModal();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !isLicenseLocked()) {
        const licModal = $("#license-modal");
        if (licModal && !licModal.classList.contains("hidden")) {
          closeLicenseModal();
        }
      }
    });

    // Full-Screen License Lock Overlay (non-dismissible — copy machine ID & activate key)
    $("#license-lock-copy-mid")?.addEventListener("click", async () => {
      const mid = state.license?.machineId || $("#license-lock-machine-id")?.textContent || "";
      const ok = await copyToClipboard(mid);
      const btn = $("#license-lock-copy-mid");
      if (ok && btn) {
        const prev = btn.textContent;
        btn.textContent = "✅ コピーしました";
        setTimeout(() => {
          btn.textContent = prev;
        }, 1600);
      }
      showToast(ok ? "端末IDをコピーしました" : "コピーに失敗しました", ok ? "success" : "error", 2000);
    });

    const handleLockOverlayActivate = async () => {
      const keyInput = $("#license-lock-key-input");
      const errEl = $("#license-lock-error");
      const actBtn = $("#license-lock-activate-btn");
      await submitLicenseActivation(keyInput?.value || "", errEl, actBtn, async () => {
        if (keyInput) keyInput.value = "";
        await loadBootstrap();
      });
    };

    $("#license-lock-activate-btn")?.addEventListener("click", handleLockOverlayActivate);
    $("#license-lock-key-input")?.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        handleLockOverlayActivate();
      }
    });

    // Warn before closing tab if unsaved changes exist
    window.addEventListener("beforeunload", (e) => {
      if (state.activeExam && state.dirty) {
        e.preventDefault();
        e.returnValue = "";
      }
    });
  }

  // --------------------------------------------------------------------------
  // Initialize
  // --------------------------------------------------------------------------
  document.addEventListener("DOMContentLoaded", () => {
    AudioEngine.initBrowserVoices();
    bindGlobalEvents();
    loadBootstrap();
  });
})();
