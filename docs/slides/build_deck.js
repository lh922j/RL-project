// 발표 자료 생성: node build_deck.js <out.pptx> [슬라이드 번호(1부터) — QA용 단일 슬라이드]
// 구성: 제목 → 목차 → 1 문제 정의 → 2 전체 파이프라인 → 3 단계별 구축(①~⑦) → 4 결과 → 5 결론
// 디자인: Pretendard, Tailwind 팔레트(slate + crimson), 둥근 카드·알약 태그
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");
const SK = process.env.PPTX_SKILL_DIR;
const { applyTheme } = require(path.join(SK, "scripts/apply_theme.js"));

const OUT = process.argv[2];
const ONLY = process.argv[3] ? Number(process.argv[3]) : null;

// Tailwind 색: slate-900 0F172A, slate-800 1E293B, slate-100 F1F5F9, slate-600 475569, slate-500 64748B,
// 강조색은 채도를 낮춘 로즈: B4485A (본색), 8A2F40 (짙은), F3B8C0 (옅은), FBECEE (바탕 틴트)
const THEME = {
  name: "Welfare RL Crimson",
  headFontFace: "Pretendard",
  bodyFontFace: "Pretendard",
  colors: {
    dk1: "0F172A", lt1: "FFFFFF", dk2: "1E293B", lt2: "F1F5F9",
    accent1: "B4485A", accent2: "475569", accent3: "64748B", accent4: "F3B8C0",
    accent5: "FBECEE", accent6: "8A2F40", hlink: "B4485A", folHlink: "64748B",
  },
};
const H = THEME.colors; // hex만 받는 곳(차트·그림자)에 쓴다
const SLATE50 = "F8FAFC", SLATE200 = "E2E8F0", SLATE400 = "94A3B8";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "복지서비스 자격 탐색 에이전트";
const C = pres.SchemeColor;
const DECK = "복지서비스 자격 탐색 에이전트";

pres.defineSlideMaster({
  title: "TITLE", background: { color: SLATE50 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.95, w: 11.7, h: 1.3, fontSize: 46, bold: true, color: C.text1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.45, w: 11.7, h: 0.8, fontSize: 22, color: C.accent3, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: SLATE50 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.72, w: 12.13, h: 0.75, fontSize: 30, bold: true, color: C.text1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: DECK, options: { x: 0.6, y: 6.98, w: 6, h: 0.3, fontSize: 10, color: SLATE400, margin: 0 } } },
  ],
  slideNumber: { x: 12.13, y: 6.98, w: 0.6, h: 0.3, fontSize: 10, color: SLATE400, align: "right" },
});
pres.defineSlideMaster({
  title: "STATEMENT", background: { color: C.text1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.72, w: 12.13, h: 0.75, fontSize: 30, bold: true, color: C.background1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: DECK, options: { x: 0.6, y: 6.98, w: 6, h: 0.3, fontSize: 10, color: C.accent3, margin: 0 } } },
  ],
  slideNumber: { x: 12.13, y: 6.98, w: 0.6, h: 0.3, fontSize: 10, color: C.accent3, align: "right" },
});

// ── 도우미 ─────────────────────────────────────────────────────────
const SHORT = process.env.DECK_SHORT === "1"; // 10분 버전: 본문 13장 + 부록
const PARTS = SHORT
  ? ["목적", "방법론", "결과", "부록"]
  : ["배경과 목적", "관련 연구와 접근", "MDP 설계", "환경 구축", "학습", "평가", "진단과 개선", "결론"];
const txt = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: "top", align: "left", ...o });
const shadow = () => ({ type: "outer", blur: 6, offset: 1, angle: 90, color: H.dk1, opacity: 0.08 });
// 카드: white(테두리+그림자, Tailwind의 bg-white border shadow-sm) / tint / dark / crimson
const card = (s, x, y, w, h, kind = "white", name = "card") => {
  const fill = { white: C.background1, tint: C.background2, dark: C.text2, crimson: C.accent1, rose: C.accent5 }[kind];
  const o = { x, y, w, h, rectRadius: 0.12, fill: { color: fill }, objectName: name };
  o.line = kind === "white" ? { color: SLATE200, width: 0.75 } : { color: fill, width: 0 };
  if (kind === "white") o.shadow = shadow();
  s.addShape(pres.ShapeType.roundRect, o);
};
// 알약 태그 (rounded-full bg-rose-100 text-rose-800)
const pill = (s, t, x, y, w, o = {}) => {
  const h = o.h || 0.3;
  s.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: h / 2, fill: { color: o.fill || C.accent5 }, line: { color: o.fill || C.accent5, width: 0 }, objectName: o.name || "pill" });
  txt(s, t, { x, y, w, h, align: "center", valign: "middle", fontSize: o.fontSize || 11, bold: true, color: o.color || C.accent6 });
};
const badge = (s, n, x, y, o = {}) => {
  const d = o.d || 0.44;
  s.addShape(pres.ShapeType.ellipse, { x, y, w: d, h: d, fill: { color: o.fill || C.accent1 }, line: { color: o.fill || C.accent1, width: 0 }, objectName: `badge-${n}` });
  txt(s, String(n), { x, y, w: d, h: d, align: "center", valign: "middle", fontSize: o.fontSize || 14, bold: true, color: o.color || C.background1 });
};
const arrow = (s, x, y, w, h, color) => s.addShape(pres.ShapeType.line, { x, y, w, h, line: { color: color || SLATE400, width: 1.5, endArrowType: "triangle" }, objectName: "arrow" });
// 상단: 파트 표시 알약 + 진행 막대(5칸)
const header = (s, m) => {
  const { part, label } = m;
  const appendix = SHORT && part === PARTS.length;                 // 10분 버전의 부록
  const t = appendix ? "부록" : `PART ${part} · ${PARTS[part - 1]}${label ? "  —  " + label : ""}`;
  pill(s, t, 0.6, 0.3, Math.max(1.1, t.length * 0.1 + 0.4), { name: "kicker" });
  if (appendix) return;
  const n = SHORT ? PARTS.length - 1 : PARTS.length;               // 진행 막대에는 부록을 넣지 않는다
  for (let i = 0; i < n; i++) {
    s.addShape(pres.ShapeType.roundRect, { x: 12.73 - n * 0.37 + i * 0.37, y: 0.42, w: 0.33, h: 0.07, rectRadius: 0.035,
      fill: { color: i < part ? C.accent1 : SLATE200 }, line: { color: i < part ? C.accent1 : SLATE200, width: 0 }, objectName: `progress-${i + 1}` });
  }
};
const bullets = (items, o = {}) => items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 6, ...o } }));
const AX = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt",
  catAxisLabelFontSize: 12, valAxisLabelFontSize: 12, dataLabelFontSize: 12, legendFontSize: 12, titleFontSize: 14,
  catAxisLabelColor: H.accent3, valAxisLabelColor: H.accent3, dataLabelColor: H.dk1, legendColor: H.dk1, titleColor: H.dk1,
  valGridLine: { color: SLATE200, size: 0.5 }, catGridLine: { style: "none" }, catAxisLineColor: SLATE200, valAxisLineShow: false };
const HEAD = (t) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 14, align: "center", valign: "middle" } });
const cell = (t, o = {}) => ({ text: t, options: { fontSize: 14, color: C.text1, fill: { color: C.background1 }, align: "center", valign: "middle", ...o } });
const BORDER = { type: "solid", color: SLATE200, pt: 0.75 };
// 차트 뒤 흰 카드
const chartCard = (s, x, y, w, h, name) => card(s, x, y, w, h, "white", name);

const slides = [];
const add = (key, master, build) => slides.push({ key, master, build });

// 1 ── 제목 ───────────────────────────────────────────────────────
add("title", "TITLE", (s, m) => {
  pill(s, "심층강화학습 프로젝트", 0.8, 1.3, 2.3, { fill: C.accent1, color: C.background1, h: 0.36, fontSize: 13 });
  s.addText(DECK, { placeholder: "title" });
  s.addText("질문·해석 라우팅에 강화학습을 적용하고, 정말 필요한지 검증하기", { placeholder: "body" });
  const steps = ["질문", "해석", "재확인", "추천"];
  steps.forEach((t, i) => {
    const x = 0.8 + i * 2.05;
    s.addShape(pres.ShapeType.roundRect, { x, y: 4.75, w: 1.75, h: 0.62, rectRadius: 0.31, fill: { color: i === 3 ? C.accent1 : C.background1 }, line: { color: i === 3 ? C.accent1 : SLATE200, width: 0.75 }, objectName: `step-${i}` });
    txt(s, t, { x, y: 4.75, w: 1.75, h: 0.62, align: "center", valign: "middle", fontSize: 18, bold: true, color: i === 3 ? C.background1 : C.text1 });
    if (i < steps.length - 1) txt(s, "›", { x: x + 1.75, y: 4.75, w: 0.3, h: 0.62, align: "center", valign: "middle", fontSize: 22, color: C.accent1 });
  });
  txt(s, "학번 / 성명", { x: 0.8, y: 6.3, w: 11.7, h: 0.4, fontSize: 16, color: C.accent3 });
  s.addNotes("안녕하세요. 복지서비스 자격 탐색 에이전트 프로젝트를 발표하겠습니다. 시민에게 질문을 하고, 자유롭게 말한 답변을 해석해서, 받을 수 있는 복지서비스를 추천하는 에이전트입니다. 이 과정의 결정을 강화학습으로 학습시켰고, 그다음 강화학습이 정말 필요했는지를 엄격하게 검증했습니다.");
});

// 2 ── 목차 ───────────────────────────────────────────────────────
add("toc", "CONTENT", (s, m) => {
  s.addText("목차", { placeholder: "title" });
  const toc = [
    ["배경과 목적", "왜 이 문제인가 · 개요와 목적 · 왜 순차 결정 문제인가"],
    ["관련 연구와 접근", "선행 연구 사례 9편 · 차별점 · 접근 방법"],
    ["MDP 설계", "상태 · 행동(평면 98 → 매크로 6) · 보상과 추천 규칙"],
    ["환경 구축", "데이터 6종 · 파이프라인 · 하네스 · 규칙 · 가구 · 답변 · 해석기"],
    ["학습", "축소판에서 알고리즘 검증 · 기법 선택 근거 · DQN 학습 · 학습된 행동"],
    ["평가", "평가 절차 · test 결과 · 더 단순한 정책과 비교 · 원인 진단"],
    ["진단과 개선", "시연으로 DQN 수리 · Actor-Critic · 학습 곡선 · 에피소드 예시 · 종합"],
    ["결론", "결론과 한계 · 향후 연구 · 참고문헌"],
  ];
  toc.forEach(([h, d], i) => {
    const y = 1.62 + i * 0.635;
    card(s, 0.6, y, 12.13, 0.55, "white", `toc-${i + 1}`);
    txt(s, String(i + 1).padStart(2, "0"), { x: 0.9, y, w: 0.9, h: 0.55, fontSize: 22, bold: true, color: C.accent1, valign: "middle" });
    txt(s, h, { x: 1.9, y, w: 3.1, h: 0.55, fontSize: 17, bold: true, valign: "middle" });
    txt(s, d, { x: 5.1, y, w: 7.4, h: 0.55, fontSize: 14, color: C.accent3, valign: "middle" });
  });
  s.addNotes("발표 순서입니다. 먼저 왜 이 문제를 골랐는지와 목적을 말씀드리고, 관련 연구와 접근 방법을 설명합니다. 그다음 이 문제를 MDP로 어떻게 세웠는지, 즉 상태와 행동과 보상을 어떻게 설계했는지 보여드립니다. 이어서 학습 환경을 어떻게 만들었는지, 알고리즘을 어떻게 검증하고 학습했는지, 평가 결과가 어땠는지를 차례로 말씀드립니다. 평가에서 드러난 문제를 진단하고 실제로 고쳐 본 과정이 일곱 번째 파트이고, 마지막으로 결론과 한계, 향후 연구로 마무리하겠습니다.");
});

// ── 1. 배경 ───────────────────────────────────────────────────────
add("bg", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("왜 이 문제인가: 몰라서 못 받는 복지", { placeholder: "title" });
  const bg = [
    ["신청주의", "복지급여는 본인이 신청해야 받습니다. 신청 방법을 모르면 아동수당 같은 보편 복지도 놓칩니다.", "서울신문, 2022.8"],
    ["조건이 복잡", "중앙부처 복지서비스만 461개. 나이·가구·소득·주거 조건이 서비스마다 다릅니다.", "한국사회보장정보원 OpenAPI"],
    ["정책도 ‘찾아가는 복지’로", "신청하지 않아도 지급하는 방향으로 전환을 추진한다는 보도가 나왔습니다.", "2026.5 보도"],
  ];
  bg.forEach(([h, d, src], i) => {
    const y = 1.7 + i * 1.32;
    card(s, 0.6, y, 6.6, 1.18, "white", `bg-${i + 1}`);
    badge(s, i + 1, 0.85, y + 0.37);
    txt(s, h, { x: 1.5, y: y + 0.1, w: 3.5, h: 0.42, fontSize: 16, bold: true, valign: "middle" });
    pill(s, src, 4.85, y + 0.16, 2.15, { h: 0.28, fontSize: 10, fill: C.background2, color: C.accent3, name: `src-${i}` });
    txt(s, d, { x: 1.5, y: y + 0.52, w: 5.5, h: 0.6, fontSize: 14, color: C.accent2, valign: "middle" });
  });
  card(s, 7.5, 1.7, 5.23, 3.82, "dark", "membership");
  pill(s, "국내 사례 · 보건복지부", 7.75, 1.92, 2.3, { fill: C.accent1, color: C.background1, name: "case-pill" });
  txt(s, "복지멤버십 (2021.9 도입)", { x: 7.75, y: 2.35, w: 4.8, h: 0.5, fontSize: 20, bold: true, color: C.background1, valign: "middle" });
  txt(s, "가입하면 소득·재산·가구 정보로 받을 가능성이 있는 서비스를 찾아 안내", { x: 7.75, y: 2.9, w: 4.75, h: 0.7, fontSize: 14, color: C.accent4 });
  txt(s, [{ text: "944만 명", options: { bold: true, fontSize: 28, color: C.background1 } }, { text: "  1년간 가입", options: { fontSize: 14, color: SLATE400 } }], { x: 7.75, y: 3.65, w: 4.75, h: 0.55, valign: "middle" });
  txt(s, [{ text: "65만 가구", options: { bold: true, fontSize: 28, color: C.background1 } }, { text: "  서비스 혜택", options: { fontSize: 14, color: SLATE400 } }], { x: 7.75, y: 4.2, w: 4.75, h: 0.55, valign: "middle" });
  txt(s, "한계: 가입해야 작동하고, 행정 정보 기준이라 상담 중 대화로 확인하는 경로는 아님", { x: 7.75, y: 4.78, w: 4.75, h: 0.65, fontSize: 13, color: SLATE400 });
  card(s, 0.6, 5.75, 12.13, 0.9, "crimson", "gap");
  txt(s, "빈칸 — 행정 정보 없이, 상담 대화만으로 받을 수 있는 서비스를 좁혀 주는 안내", { x: 0.9, y: 5.75, w: 11.5, h: 0.9, fontSize: 18, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("왜 이 주제를 골랐는지부터 말씀드리겠습니다. 우리나라 복지급여는 기본적으로 신청주의라서 본인이 신청해야 받습니다. 그래서 신청 방법을 모르면 보편적인 복지도 놓치게 됩니다. 게다가 중앙부처 복지서비스만 461개이고 조건이 서비스마다 다릅니다. 정부도 이 문제를 알고 있어서, 2021년 9월에 복지멤버십을 도입했습니다. 가입하면 행정 정보로 받을 만한 서비스를 안내해 주는 제도로, 1년간 944만 명이 가입하고 65만 가구가 혜택을 받았다고 보도됐습니다. 다만 가입해야 작동하고 행정 정보에 기반합니다. 저희가 본 빈칸은, 행정 정보 없이 상담 대화만으로 받을 수 있는 서비스를 좁혀 주는 안내입니다.");
});

// ── 1. 개요와 목적 ──────────────────────────────────────────────────
add("overview", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("프로젝트 개요와 목적", { placeholder: "title" });
  card(s, 0.6, 1.7, 5.4, 4.95, "white", "overview");
  pill(s, "개요", 0.85, 1.92, 0.9, { name: "ov-pill" });
  txt(s, "시민이 “받을 수 있는 지원이 있나요?”라고 물으면, 에이전트가 질문하고 자유 서술 답변을 해석해 받을 수 있는 복지서비스를 추천합니다.", { x: 0.85, y: 2.4, w: 4.9, h: 1.3, fontSize: 16 });
  const flow = [["시민", "조건을 말로 답함", "tint"], ["에이전트", "질문 · 해석 · 재확인", "crimson"], ["추천", "자격 서비스 목록", "tint"]];
  flow.forEach(([h, d, kind], i) => {
    const y = 3.85 + i * 0.92;
    card(s, 0.85, y, 4.9, 0.74, kind, `ov-flow-${i}`);
    const on = kind === "crimson";
    txt(s, h, { x: 1.1, y, w: 1.5, h: 0.74, fontSize: 16, bold: true, color: on ? C.background1 : C.text1, valign: "middle" });
    txt(s, d, { x: 2.6, y, w: 3.0, h: 0.74, fontSize: 14, color: on ? C.accent5 : C.accent2, valign: "middle" });
  });
  const goals = [
    ["실제 규칙 기반 시뮬레이터", "공공 API 규칙 34개 + 통계로 보정한 가구 11만 + 해석이 어려운 답변 3,888문장"],
    ["강화학습으로 결정 학습", "무엇을 물을지, 어떤 해석기로 읽을지, 다시 물을지, 언제 멈출지"],
    ["객관적인 검증", "강한 비교군과 사전 등록 평가로 ‘RL이 정말 필요한가’에 답하기"],
  ];
  goals.forEach(([h, d], i) => {
    const y = 1.7 + i * 1.7;
    card(s, 6.3, y, 6.43, 1.52, "white", `goal-${i + 1}`);
    txt(s, `목적 ${i + 1}`, { x: 6.55, y: y + 0.15, w: 1.2, h: 0.4, fontSize: 14, bold: true, color: C.accent1, valign: "middle" });
    txt(s, h, { x: 7.75, y: y + 0.15, w: 4.8, h: 0.4, fontSize: 17, bold: true, valign: "middle" });
    txt(s, d, { x: 6.55, y: y + 0.65, w: 6.0, h: 0.75, fontSize: 14, color: C.accent2 });
  });
  s.addNotes("프로젝트 개요입니다. 시민이 받을 수 있는 지원이 있냐고 물으면, 에이전트가 질문을 하고, 시민이 말로 한 답을 해석해서 받을 수 있는 복지서비스를 추천합니다. 목적은 세 가지입니다. 첫째, 실제 공공 규칙에 기반한 시뮬레이터를 만드는 것입니다. 둘째, 그 안에서 무엇을 물을지, 어떤 해석기로 읽을지, 다시 물을지, 언제 멈출지를 강화학습으로 배우는 것입니다. 셋째, 강화학습이 정말 필요한지를 강한 비교군과 미리 정한 평가 절차로 객관적으로 검증하는 것입니다.");
});

// 3 ── 1. 문제 정의 ─────────────────────────────────────────────────
add("decisions", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("네 가지 결정이 이어지는 순차 결정 문제", { placeholder: "title" });
  txt(s, [
    { text: "중앙부처 복지서비스만 461개이고, 조건이 서비스마다 달라 스스로 찾기 어렵습니다.", options: { breakLine: true, paraSpaceAfter: 10 } },
    { text: "시민의 답은 자유로운 말이라 해석이 필요합니다.", options: { breakLine: true, paraSpaceAfter: 10 } },
    { text: "전제 — 해석 수단마다 비용과 정확도가 다르다 (규칙 · 로컬 LLM 1.7B · 8B)", options: { bold: true, color: C.accent6 } },
  ], { x: 0.6, y: 1.7, w: 4.5, h: 2.2, fontSize: 16 });
  card(s, 0.6, 4.0, 4.5, 1.25, "rose", "quote");
  txt(s, [
    { text: "“한 200 좀 넘어요”", options: { bold: true, fontSize: 18, color: C.accent6, breakLine: true } },
    { text: "규칙으로 읽을까, LLM에 맡길까, 다시 물을까?", options: { fontSize: 14, color: C.accent6 } },
  ], { x: 0.85, y: 4.17, w: 4.0, h: 0.95 });
  const items = [
    ["무엇을 물을까", "남은 후보 서비스를 가장 많이 가르는 조건부터"],
    ["어떤 해석기로 읽을까", "규칙(무료) · 로컬 LLM 1.7B · 8B"],
    ["다시 물을까", "답이 애매하면 같은 것을 다시 질문"],
    ["언제 멈추고 추천할까", "질문과 해석에는 비용이 든다"],
  ];
  items.forEach(([h, d], i) => {
    const x = 5.5 + (i % 2) * 3.72, y = 1.7 + Math.floor(i / 2) * 1.8;
    card(s, x, y, 3.5, 1.6, "white", `decision-${i + 1}`);
    badge(s, i + 1, x + 0.25, y + 0.25);
    txt(s, h, { x: x + 0.85, y: y + 0.25, w: 2.5, h: 0.44, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d, { x: x + 0.25, y: y + 0.85, w: 3.0, h: 0.65, fontSize: 14, color: C.accent2 });
  });
  card(s, 0.6, 5.6, 12.13, 1.05, "crimson", "question");
  txt(s, "앞의 결정이 뒤의 선택지를 바꾸고, 보상은 대화가 끝나야 나온다 → 강화학습의 문제. 단순한 규칙보다 나은가?", { x: 0.9, y: 5.6, w: 11.5, h: 1.05, fontSize: 17, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("목적 2를 구체적인 결정으로 풀어 보겠습니다. 상담 에이전트는 네 가지를 결정해야 합니다. 무엇을 물을지, 답변을 어떤 해석기로 읽을지, 다시 물을지, 그리고 언제 멈추고 추천할지입니다. 예를 들어 소득을 물었는데 '한 200 좀 넘어요'라는 답이 오면, 규칙으로 읽을지, 비용을 내고 LLM에 맡길지, 아예 다시 물을지를 정해야 합니다. 이 결정들은 따로 떨어져 있지 않습니다. 무엇을 물었느냐에 따라 다음에 물을 것이 달라지고, 잘 추천했는지는 대화가 끝나야 알 수 있습니다. 행동의 결과가 뒤늦게 돌아오는 순차 결정 문제이고, 그래서 강화학습으로 다뤘습니다. 동시에, 이 결정들에 강화학습이 정말 필요한지도 검증 대상으로 삼았습니다.");
});

// ── 2. 관련 연구 ① ─────────────────────────────────────────────────
const refTable = (s, rows, y) => {
  const t = [[HEAD("연구"), HEAD("무엇을 했나"), HEAD("우리가 가져온 것 · 다른 점")]].concat(rows.map(([a, b, c]) => [
    cell(a, { bold: true, align: "left", fontSize: 13 }), cell(b, { align: "left", fontSize: 13 }), cell(c, { align: "left", fontSize: 13, color: C.accent6 })]));
  s.addTable(t, { x: 0.6, y, w: 12.13, colW: [2.75, 4.69, 4.69], rowH: 0.62, border: BORDER, margin: [0.04, 0.12, 0.04, 0.12], objectName: "ref-table" });
};
add("ref1", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("관련 연구 ①: 비용을 내고 정보를 모으는 문제", { placeholder: "title" });
  refTable(s, [
    ["Golovin & Krause\n(JAIR 2011)", "관측이 정확하면 greedy 질문 선택이 최적에 가깝다는 보장(적응형 부분모듈성)", "greedy 질문 순서를 baseline과 매크로 행동의 질문 순서로 사용"],
    ["Golovin, Krause & Ray\n(NeurIPS 2010)", "관측에 노이즈가 있으면 정보이득 greedy가 크게 나빠질 수 있음을 보이고 EC² 제안", "답변 해석에 오류가 있는 우리 문제에는 학습할 여지가 있다는 근거"],
    ["Javdani et al.\n(AISTATS 2014)", "가설 하나를 맞히는 대신 ‘어느 결정 영역인가’를 식별하는 문제로 정식화", "목표는 속성 값 전부가 아니라 자격 서비스 집합의 결정"],
    ["Janisch et al.\n(AAAI 2019)", "DQN으로 비용 있는 특성을 하나씩 획득하며 분류", "가장 가까운 선행. 단 획득한 값이 정확하다고 가정 — 우리는 해석 노이즈"],
    ["Krale et al.\n(ICAPS 2023)", "측정 비용을 낼지 말지를 RL로 결정 (Act-Then-Measure)", "측정 결과에 노이즈가 없다고 가정 — 우리는 다시 읽기·다시 묻기"],
  ], 1.7);
  card(s, 0.6, 5.75, 12.13, 0.9, "dark", "ref1-sum");
  txt(s, "정리 — 관측이 정확하면 greedy가 최적에 가깝다. 해석 오류가 섞일 때 학습이 값을 하는지가 우리의 질문", { x: 0.9, y: 5.75, w: 11.5, h: 0.9, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("관련 연구를 찾아보면서 두 갈래의 사례를 정리했습니다. 첫째는 비용을 내고 정보를 모으는 문제입니다. Golovin과 Krause는 관측이 정확하면 greedy로 질문을 고르는 것이 최적에 가깝다는 보장을 줬고, 그래서 저희는 greedy 질문 순서를 비교군과 매크로 행동에 그대로 썼습니다. 반대로 같은 저자들의 2010년 연구는 관측에 노이즈가 있으면 정보이득 greedy가 크게 나빠질 수 있음을 보였습니다. 답변 해석에 오류가 있는 우리 문제에 학습할 여지가 있다는 근거입니다. Javdani 등은 이런 문제를 결정 영역을 식별하는 문제로 정식화했고, 저희 목표도 속성 값 전부가 아니라 자격 서비스 집합입니다. 가장 가까운 선행 연구는 DQN으로 비용 있는 특성을 순차 획득한 Janisch 등의 연구와, 측정 여부를 RL로 정한 Krale 등의 연구입니다. 다만 둘 다 얻은 값이 정확하다고 가정합니다. 저희는 그 값에 해석 오류가 섞인다는 점이 다릅니다.");
});

// ── 2. 관련 연구 ② ─────────────────────────────────────────────────
add("ref2", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("관련 연구 ②: 대화 관리와 LLM 라우팅", { placeholder: "title" });
  refTable(s, [
    ["Williams & Young\n(CSL 2007)", "음성 대화 시스템을 POMDP로 정식화, 음성 인식 오류를 관측 노이즈로 처리", "부분 관측 정식화와 ‘다시 묻기(명시적 확인)’ 행동을 가져옴"],
    ["Hu et al., UoT\n(NeurIPS 2024)", "LLM이 불확실성을 따져 정보이득이 큰 질문을 계획", "질문 선택만 다룸 — 우리는 답변 해석 비용까지 함께 결정"],
    ["Chen et al., FrugalGPT\n(2023)", "싼 모델부터 호출하고 답변 품질이 충분하면 멈추는 cascade", "임계값 cascade를 비교군으로 구현"],
    ["Ong et al., RouteLLM\n(ICLR 2025)", "선호 데이터로 질의를 강한·약한 모델에 보내는 지도학습 라우터", "질의 한 번 단위 — 우리는 대화 중 순차 결정"],
  ], 1.7);
  card(s, 0.6, 5.0, 12.13, 1.65, "crimson", "novelty");
  txt(s, [
    { text: "차별점", options: { bold: true, fontSize: 15, color: C.accent5, breakLine: true, paraSpaceAfter: 4 } },
    { text: "이미 받은 답변을 더 비싼 해석기로 ‘다시 읽기’를 행동으로 두고, 언제 멈출지를 답변 품질이 아니라 최종 추천의 가치로 학습합니다.", options: { bold: true, fontSize: 18 } },
  ], { x: 0.9, y: 5.0, w: 11.5, h: 1.65, color: C.background1, valign: "middle" });
  s.addNotes("두 번째 갈래는 대화와 LLM입니다. Williams와 Young은 음성 대화 시스템을 POMDP로 정식화해서 인식 오류를 관측 노이즈로 다뤘습니다. 저희의 부분 관측 정식화와 다시 묻기 행동은 여기서 가져왔습니다. UoT는 LLM이 정보이득이 큰 질문을 고르는 연구인데, 질문 선택만 다룹니다. LLM 라우팅 쪽에는 FrugalGPT와 RouteLLM이 있습니다. FrugalGPT는 싼 모델부터 부르고 답이 충분하면 멈추는 cascade이고, 저희는 이것을 비교군으로 구현했습니다. RouteLLM은 질의 한 번 단위의 지도학습 라우터입니다. 저희 차별점은 이미 받은 답을 더 비싼 해석기로 다시 읽는 것을 행동으로 두고, 멈추는 기준을 답변 품질이 아니라 최종 추천의 가치로 학습한다는 점입니다.");
});

// ── 2. 접근 방법 ───────────────────────────────────────────────────
add("approach", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("접근 방법: 네 단계로 풀었다", { placeholder: "title" });
  const steps = [
    ["실제 규칙으로 시뮬레이터", "실제 상담 기록은 개인정보라 쓸 수 없음", "공공 API 규칙 + 공개 합성 페르소나 + 공식 통계 보정"],
    ["해석 오류를 재현", "답변의 정답을 알아야 해석기를 평가할 수 있음", "LLM은 말투, 코드는 숫자. 해석기 출력은 미리 캐싱"],
    ["검증 후 학습", "RL 구현이 틀려도 결과는 나옴", "축소판에서 DP 최적값과 대조한 뒤 본 환경에서 DQN"],
    ["강한 비교 + 사전 등록", "약한 비교군에 이기는 건 증거가 아님", "greedy·VoI·cascade 등과 비교, 기준을 먼저 커밋"],
  ];
  steps.forEach(([h, why, how], i) => {
    const x = 0.6 + i * 3.1;
    card(s, x, 1.7, 2.85, 3.3, i === 3 ? "crimson" : "white", `appr-${i + 1}`);
    const on = i === 3;
    badge(s, i + 1, x + 0.22, 1.9, on ? { fill: C.background1, color: C.accent1 } : {});
    txt(s, h, { x: x + 0.22, y: 2.45, w: 2.45, h: 0.75, fontSize: 17, bold: true, color: on ? C.background1 : C.text1 });
    txt(s, [{ text: "왜  ", options: { bold: true, color: on ? C.accent5 : C.accent1 } }, { text: why }], { x: x + 0.22, y: 3.25, w: 2.45, h: 0.75, fontSize: 13, color: on ? C.background1 : C.accent2 });
    txt(s, [{ text: "어떻게  ", options: { bold: true, color: on ? C.accent5 : C.accent1 } }, { text: how }], { x: x + 0.22, y: 4.05, w: 2.45, h: 0.85, fontSize: 13, color: on ? C.background1 : C.accent2 });
    if (i < 3) arrow(s, x + 2.88, 3.35, 0.19, 0);
  });
  card(s, 0.6, 5.25, 12.13, 1.4, "white", "changes");
  txt(s, "계획과 달라진 것 (모두 기록)", { x: 0.85, y: 5.35, w: 6, h: 0.4, fontSize: 15, bold: true, valign: "middle" });
  const ch = ["행동 공간: 평면 98 → 매크로 6", "생성 모델: EXAONE → Gemma 4", "이관 비용: 0.5 → 1.5", "seed: 10 → 5"];
  ch.forEach((t, i) => pill(s, t, 0.85 + i * 2.95, 5.9, 2.8, { h: 0.4, fontSize: 12, name: `chg-${i}` }));
  s.addNotes("이런 사례를 바탕으로 네 단계로 접근했습니다. 첫째, 실제 상담 기록은 개인정보라 쓸 수 없어서, 공공 API의 실제 규칙과 공개된 합성 페르소나, 공식 통계로 시뮬레이터를 만들었습니다. 둘째, 해석기를 평가하려면 답변의 정답을 알아야 하므로, LLM은 말투만 쓰고 숫자는 코드가 채우게 했습니다. 셋째, 강화학습은 구현이 틀려도 결과가 나오기 때문에, 정답을 아는 축소판에서 DP와 먼저 대조한 뒤 본 환경에서 DQN을 학습했습니다. 넷째, 약한 비교군을 이기는 것은 증거가 아니므로 greedy, VoI, cascade 같은 강한 비교군을 두고 판정 기준을 미리 커밋했습니다. 계획과 달라진 점도 모두 기록했습니다. 행동 공간을 매크로 여섯 개로 줄였고, 생성 모델을 Gemma 4로 바꿨고, 이관 비용을 1.5로 올렸고, seed는 일정 때문에 다섯 개로 줄였습니다.");
});

// ── 3. 데이터 ─────────────────────────────────────────────────────
add("data", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("활용한 데이터 6종과 저장 방식", { placeholder: "title" });
  const c13 = (t, o = {}) => cell(t, { fontSize: 13, align: "left", ...o });
  const rows = [
    [HEAD("데이터"), HEAD("제공"), HEAD("용도"), HEAD("규모")],
    [c13("중앙부처 복지서비스 OpenAPI", { bold: true }), c13("한국사회보장정보원 (공공데이터포털)"), c13("선정기준 → 규칙"), c13("461개")],
    [c13("Nemotron-Personas-Korea", { bold: true }), c13("NVIDIA, Hugging Face (CC BY 4.0)"), c13("시민 페르소나"), c13("11만 명")],
    [c13("2026 기준 중위소득", { bold: true }), c13("보건복지부"), c13("소득 % 환산·급여 기준선"), c13("가구원 수별")],
    [c13("주거실태조사 2024", { bold: true }), c13("국토교통부"), c13("점유 형태(자가율) 보정"), c13("연령대별")],
    [c13("가계금융복지조사", { bold: true }), c13("국가데이터처·한국은행·금감원"), c13("연령별 빈곤율 보정"), c13("연령대별")],
    [c13("출생통계 2025", { bold: true }), c13("국가데이터처"), c13("자녀 수·나이 보정"), c13("—")],
  ];
  s.addTable(rows, { x: 0.6, y: 1.7, w: 8.3, colW: [2.75, 2.65, 1.9, 1.0], rowH: 0.62, border: BORDER, margin: [0.04, 0.1, 0.04, 0.1], objectName: "data-table" });
  card(s, 9.2, 1.7, 3.53, 4.95, "dark", "storage");
  pill(s, "DB 서버 없이 파일로", 9.45, 1.92, 2.2, { fill: C.accent1, color: C.background1, name: "db-pill" });
  const st = [["Parquet", "가구 11만"], ["JSONL", "서비스 · 답변 · 해석 캐시"], ["YAML", "규칙 · 가드레일 · 가설"], ["git", "버전 관리 · 사전 등록 증거"]];
  st.forEach(([h, d], i) => {
    const y = 2.45 + i * 0.68;
    txt(s, h, { x: 9.45, y, w: 1.1, h: 0.5, fontSize: 15, bold: true, color: C.accent4, valign: "middle" });
    txt(s, d, { x: 10.55, y, w: 2.05, h: 0.5, fontSize: 13, color: C.background1, valign: "middle" });
  });
  txt(s, "왜: 노트북 1대, 읽기 위주, 복잡한 질의가 없음. 파일과 git으로 재현성 확보", { x: 9.45, y: 5.25, w: 3.05, h: 1.2, fontSize: 13, color: SLATE400 });
  s.addNotes("네 번째 파트, 환경 구축입니다. 학습 환경을 어떤 재료로 만들었는지 보겠습니다. 데이터는 여섯 종류를 썼습니다. 서비스 규칙은 한국사회보장정보원이 공공데이터포털에 제공하는 중앙부처 복지서비스 API에서 461개를 받았습니다. 시민은 엔비디아가 허깅페이스에 CC BY 라이선스로 공개한 한국어 합성 페르소나에서 11만 명을 썼습니다. 페르소나에 없는 소득, 점유 형태, 자녀 정보는 보건복지부 기준중위소득, 국토부 주거실태조사, 가계금융복지조사, 출생통계로 보정했습니다. 저장은 별도 DB 서버 없이 파일로 했습니다. 가구는 Parquet, 서비스와 답변, 해석 결과는 JSONL, 규칙과 설정은 YAML로 두고 git으로 관리합니다. 노트북 한 대에서 읽기 위주로 쓰고 복잡한 질의가 없어서 DB가 필요하지 않았고, 파일과 git이 재현성에도 유리했습니다.");
});

// 4 ── 3. 전체 파이프라인 ─────────────────────────────────────────────
add("pipeline", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("전체 파이프라인 구조", { placeholder: "title" });
  const COLS = [[0.6, 2.05], [2.95, 2.05], [5.3, 2.05], [7.75, 1.95], [10.1, 2.63]];
  ["원천 데이터", "가공", "산출", "환경", "학습·평가"].forEach((t, i) => {
    txt(s, t, { x: COLS[i][0], y: 1.62, w: COLS[i][1], h: 0.3, fontSize: 12, bold: true, color: C.accent3, align: "center", valign: "middle" });
  });
  const ROWS = [2.05, 3.3, 4.55], BH = 0.95;
  const box = (ci, ri, t, o = {}) => {
    const [x, w] = COLS[ci], y = ROWS[ri], h = o.h || BH;
    card(s, x, y, w, h, o.kind || "white", o.name || `node-${ci}-${ri}`);
    txt(s, t, { x: x + 0.12, y, w: w - 0.24, h, align: "center", valign: "middle", fontSize: 14, bold: !!o.bold,
      color: o.kind === "crimson" || o.kind === "dark" ? C.background1 : C.text1 });
    if (o.gate) pill(s, o.gate, x + w - 1.45, y - 0.15, 1.4, { h: 0.28, fontSize: 10, fill: C.accent1, color: C.background1, name: "gate" });
  };
  const rowsDef = [
    ["복지서비스 API\n461개", "판정 가능\n서비스 분류", ["규칙 34개\n원문 인용", "규칙 가드레일"]],
    ["페르소나 11만\n+ 공식 통계", "가구 속성 보강\n통계 보정", ["가구 11만\n70/15/15 분할", null]],
    [["Gemma 4\n답변 틀 생성", "답변 가드레일"], "숫자 렌더링\n3,888문장", ["해석기 3종\n출력 캐싱", "해석기 가드레일"]],
  ];
  rowsDef.forEach((r, ri) => {
    r.forEach((c, ci) => {
      const [t, gate] = Array.isArray(c) ? c : [c, null];
      box(ci, ri, t, { gate, kind: ci === 0 ? "tint" : "white" });
      if (ci < 2) arrow(s, COLS[ci][0] + COLS[ci][1] + 0.03, ROWS[ri] + BH / 2, 0.24, 0);
    });
    arrow(s, 7.38, ROWS[ri] + BH / 2, 0.34, 0, H.accent1);
  });
  // 환경
  const ey = ROWS[0], eh = ROWS[2] + BH - ROWS[0];
  card(s, 7.75, ey, 1.95, eh, "dark", "env");
  txt(s, [
    { text: "MDP 시뮬레이터", options: { bold: true, fontSize: 16, breakLine: true, paraSpaceAfter: 10 } },
    { text: "상태 · 행동 · 보상", options: { fontSize: 14, color: C.accent4, breakLine: true, paraSpaceAfter: 10 } },
    { text: "학습 중", options: { fontSize: 14, color: SLATE400, breakLine: true } },
    { text: "LLM 호출 없음", options: { fontSize: 14, color: SLATE400 } },
  ], { x: 7.9, y: ey, w: 1.65, h: eh, align: "center", valign: "middle", color: C.background1 });
  arrow(s, 9.73, ROWS[0] + BH / 2, 0.34, 0, H.accent1);
  box(4, 0, "baseline 5종 · DQN 학습", { bold: true });
  box(4, 1, "val 평가 · 모델 선택", { gate: "에이전트 가드레일" });
  box(4, 2, "test 1회 평가 → 잠금", { kind: "crimson", bold: true });
  arrow(s, 11.415, ROWS[0] + BH + 0.03, 0, 0.24);
  arrow(s, 11.415, ROWS[1] + BH + 0.03, 0, 0.24);
  pill(s, "사후 확인: 상용 해석기(GPT-5.6 Luna)로도 읽힘", 4.35, 5.5, 3.35, { h: 0.28, fontSize: 10, fill: C.text2, color: C.background1, name: "luna-branch" });
  card(s, 0.6, 5.85, 12.13, 0.8, "white", "runner");
  pill(s, "하네스 러너", 0.85, 6.1, 1.3, { name: "runner-pill" });
  txt(s, "단위 테스트 → 단계 실행 → 게이트 확인. 게이트에 걸리면 그 자리에서 멈춥니다. 해석기 출력은 미리 캐싱해 학습은 빠르고 재현 가능합니다.", { x: 2.35, y: 5.85, w: 10.2, h: 0.8, fontSize: 14, valign: "middle", color: C.accent2 });
  s.addNotes("이 데이터들이 어떻게 엮이는지 전체 파이프라인으로 보겠습니다. 왼쪽부터 원천 데이터, 가공, 산출, 환경, 학습과 평가 순서입니다. 위 줄은 서비스입니다. 복지서비스 공공 API에서 461개를 받아, 판정 가능한 서비스를 골라 34개를 규칙으로 옮겼습니다. 가운데 줄은 가구입니다. 합성 페르소나 11만 명에 가구 정보를 보강하고 공식 통계로 보정했습니다. 아래 줄은 답변입니다. LLM이 답변 틀을 만들고, 코드가 숫자를 채워 3,888문장을 만든 뒤, 해석기 세 종류의 출력을 미리 캐싱했습니다. 이 세 줄이 MDP 시뮬레이터로 모이고, baseline과 DQN을 학습해 val에서 고른 뒤, test는 딱 한 번 평가하고 잠갔습니다. 빨간 표시가 가드레일이 걸린 지점이고, 하네스 러너가 단계를 차례로 실행하면서 게이트에서 멈춥니다. 이제 이 단계들을 하나씩 따라가 보겠습니다.");
});

// 5 ── 2. 하네스 ────────────────────────────────────────────────────
add("harness", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("가드레일은 soft로 시작해 hard로 승격", { placeholder: "title" });
  const flow = [
    ["새 검사", "모든 검사는 경고만 내는 soft로 시작", "white"],
    ["soft: 경고", "실행은 계속하고 경고를 기록", "white"],
    ["검토", "오탐이면 검사를, 실제 문제면 데이터·기준을 수정", "white"],
    ["hard: 차단", "경고 0건이 유지되면 승격. 위반 시 실패", "crimson"],
  ];
  flow.forEach(([h, d, kind], i) => {
    const x = 0.6 + i * 3.1;
    card(s, x, 1.7, 2.8, 1.5, kind, `flow-${i + 1}`);
    const fg = kind === "crimson" ? C.background1 : C.text1;
    txt(s, h, { x: x + 0.25, y: 1.82, w: 2.3, h: 0.45, fontSize: 18, bold: true, color: kind === "crimson" ? C.background1 : C.accent1, valign: "middle" });
    txt(s, d, { x: x + 0.25, y: 2.3, w: 2.3, h: 0.8, fontSize: 14, color: fg });
    if (i < flow.length - 1) arrow(s, x + 2.83, 2.45, 0.24, 0);
  });
  const rows = [
    [HEAD("단계"), HEAD("대표 검사"), HEAD("실제로 잡은 것")],
    [cell("규칙", { bold: true }), cell("원문 인용 일치 · 임계값 근거 · 구간 경계"), cell("첫 빌드 경고 64건 → 2026 생계급여 30% → 32% 갱신")],
    [cell("답변", { bold: true }), cell("자리표시자 개수 · 단위 중복 · 한글 비율"), cell("단위 중복 43건 → 버리지 않고 수리 단계 추가")],
    [cell("해석기", { bold: true }), cell("JSON 형식 · 값 범위"), cell("위반 출력은 ‘판단 불가’로 처리")],
    [cell("에이전트", { bold: true }), cell("마스킹 위반 · 턴 상한 · 근거 없는 추천"), cell("평면 DQN의 병적 행동(이관 도피)을 먼저 드러냄")],
    [cell("실험", { bold: true }), cell("test 1회 평가"), cell("잠금 파일로 강제 — 재평가 불가")],
  ];
  s.addTable(rows, { x: 0.6, y: 3.5, w: 12.13, colW: [1.6, 4.6, 5.93], rowH: 0.5, border: BORDER, objectName: "guard-table" });
  s.addNotes("파이프라인의 각 단계에는 하네스, 즉 가드레일과 평가가 붙어 있습니다. 모든 검사는 경고만 내는 soft로 시작합니다. 경고가 나오면 검토해서, 오탐이면 검사를 고치고 실제 문제면 데이터나 기준을 고칩니다. 경고가 0건으로 유지되면 위반 시 실패하는 hard로 승격합니다. 예를 들어 규칙 단계에서는 첫 빌드에 경고가 64건 나왔고, 그 과정에서 2026년 생계급여 기준이 30퍼센트에서 32퍼센트로 바뀐 것을 반영했습니다. 에이전트 가드레일은 평면 DQN이 이관으로 도피하는 병적인 행동을 먼저 드러냈습니다. test 1회 평가도 잠금 파일로 강제했습니다.");
});

// 6 ── ① 서비스 규칙 ───────────────────────────────────────────────
add("s1rules", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("① 공공 API에서 서비스 규칙 34개로", { placeholder: "title" });
  const fun = [["461", "중앙부처 복지서비스", "공공데이터 OpenAPI로 수집"], ["66~166", "판정 가능 후보", "키워드로 대상·조건 분류"], ["34", "규칙으로 작성", "선정기준을 규칙 DSL로"]];
  fun.forEach(([n, h, d], i) => {
    const y = 1.7 + i * 1.65;
    card(s, 0.6, y, 4.6, 1.45, i === 2 ? "crimson" : "white", `funnel-${i + 1}`);
    const fg = i === 2 ? C.background1 : C.text1;
    txt(s, n, { x: 0.85, y, w: 2.0, h: 1.45, fontSize: 32, bold: true, color: i === 2 ? C.background1 : C.accent1, valign: "middle" });
    txt(s, [{ text: h, options: { bold: true, fontSize: 16, breakLine: true } }, { text: d, options: { fontSize: 14, color: i === 2 ? C.accent5 : C.accent3 } }],
      { x: 2.95, y, w: 2.15, h: 1.45, valign: "middle", color: fg });
  });
  card(s, 5.5, 1.7, 7.23, 3.1, "dark", "rule-example");
  pill(s, "규칙 예시 — services_rules.yaml", 5.8, 1.92, 3.0, { fill: C.text1, color: C.accent4, name: "code-pill" });
  txt(s, [
    { text: "name: 생계급여(맞춤형 급여)", options: { breakLine: true } },
    { text: "rule: {attr: income_pct, lte: 32}", options: { breakLine: true, color: C.accent4 } },
    { text: "evidence:", options: { breakLine: true } },
    { text: "  quote: \"생계급여 기준 중위소득 32% 이하\"", options: { breakLine: true } },
    { text: "dropped_conditions:", options: { breakLine: true } },
    { text: "  - 부양의무자 기준" },
  ], { x: 5.8, y: 2.4, w: 6.7, h: 2.3, fontSize: 14, color: C.background1, paraSpaceAfter: 4 });
  const pts = [["원문 인용", "조건마다 원문을 그대로 옮기고, 가드레일이 원문 포함 여부를 검사"], ["버린 조건 기록", "재산·장애 등 관측할 수 없는 조건은 빼고 한계로 남김"], ["예시로 검증", "규칙마다 자격/비자격 예시 가구를 붙여 테스트"]];
  pts.forEach(([h, d], i) => {
    const x = 5.5 + i * 2.46;
    card(s, x, 5.05, 2.31, 1.6, "white", `rule-pt-${i + 1}`);
    txt(s, h, { x: x + 0.2, y: 5.17, w: 1.95, h: 0.4, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: x + 0.2, y: 5.6, w: 1.95, h: 1.0, fontSize: 12, color: C.accent2 });
  });
  s.addNotes("이제 환경을 단계별로 보겠습니다. 첫 단계는 서비스 규칙입니다. 앞에서 말씀드린 공공 API로 461개를 수집했습니다. 키워드로 판정 가능한 후보를 분류했고, 그중 핵심 34개의 선정기준을 규칙 언어로 옮겼습니다. 예를 들어 생계급여는 기준중위소득 32퍼센트 이하라는 규칙이고, 근거가 되는 원문을 그대로 인용해 둡니다. 부양의무자 기준이나 재산, 장애처럼 관측할 수 없는 조건은 빼고, 뺐다는 사실을 한계로 기록했습니다. 규칙마다 예시 가구를 붙여 테스트합니다.");
});

// 7 ── ② 가구 ─────────────────────────────────────────────────────
add("s2hh", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("② 합성 가구 11만, 공식 통계로 보정", { placeholder: "title" });
  card(s, 0.6, 1.7, 3.7, 4.95, "white", "persona");
  txt(s, "11만", { x: 0.9, y: 1.9, w: 3.1, h: 1.0, fontSize: 54, bold: true, color: C.accent1, valign: "middle" });
  txt(s, "Nemotron-Personas-Korea\n페르소나", { x: 0.9, y: 2.9, w: 3.1, h: 0.7, fontSize: 15, bold: true });
  txt(s, "나이·성별·지역·직업은 페르소나에서 가져오고, 없는 속성은 조건부 샘플링으로 보강합니다.", { x: 0.9, y: 3.7, w: 3.1, h: 1.0, fontSize: 14, color: C.accent2 });
  ["가구원 수", "자녀 수·막내 나이", "배우자·취업", "점유 형태", "월소득"].forEach((t, i) => {
    pill(s, t, 0.9 + (i % 2) * 1.6, 4.85 + Math.floor(i / 2) * 0.42, 1.5, { name: `attr-${i}` });
  });
  txt(s, "보정에 쓴 공식 통계", { x: 4.6, y: 1.7, w: 4.3, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
  const stats = [["기준중위소득 2026", "소득을 중위소득 대비 %로 환산"], ["주거실태조사", "청년·고령 자가율"], ["가계금융복지조사", "연령별 빈곤율"], ["출생통계", "자녀 수·나이 분포"]];
  stats.forEach(([h, d], i) => {
    const y = 2.2 + i * 1.12;
    card(s, 4.6, y, 4.3, 0.98, "white", `stat-src-${i + 1}`);
    badge(s, i + 1, 4.82, y + 0.27);
    txt(s, h, { x: 5.42, y: y + 0.1, w: 3.3, h: 0.42, fontSize: 15, bold: true, valign: "middle" });
    txt(s, d, { x: 5.42, y: y + 0.5, w: 3.3, h: 0.38, fontSize: 14, color: C.accent3, valign: "middle" });
  });
  card(s, 9.2, 1.7, 3.53, 4.95, "dark", "gng1");
  pill(s, "go/no-go 기준 1 통과", 9.45, 1.95, 2.2, { fill: C.accent1, color: C.background1, name: "gng1-pill" });
  txt(s, "3.36", { x: 9.45, y: 2.45, w: 3.0, h: 1.0, fontSize: 54, bold: true, color: C.background1, valign: "middle" });
  txt(s, "가구당 평균 자격 서비스 수 (기준 2~10)", { x: 9.45, y: 3.45, w: 3.0, h: 0.7, fontSize: 14, color: C.accent4 });
  txt(s, bullets(["0개인 가구 20%", "1~10개 71%", "분할: 가구 ID 해시로 train 70 / val 15 / test 15"], { color: C.background1 }), { x: 9.45, y: 4.35, w: 3.0, h: 2.1, fontSize: 14, color: C.background1 });
  s.addNotes("두 번째 단계는 가구입니다. 엔비디아가 공개한 한국어 합성 페르소나 11만 명을 썼습니다. 나이, 지역, 직업은 페르소나에 있지만 가구원 수, 자녀, 점유 형태, 소득은 없어서 조건부 샘플링으로 보강했습니다. 이때 2026년 기준중위소득, 주거실태조사의 청년과 고령층 자가율, 가계금융복지조사의 연령별 빈곤율, 출생통계에 맞춰 분포를 보정했습니다. 사전에 정한 기준 1은 가구당 자격 서비스 수가 평균 2에서 10 사이여야 한다는 것이었는데, 평균 3.36으로 통과했습니다. 가구는 ID 해시로 train, val, test를 7 대 1.5 대 1.5로 나눴습니다.");
});

// 8 ── ③ 답변 ─────────────────────────────────────────────────────
add("s3ans", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("③ LLM은 말투만, 숫자는 코드가 채운다", { placeholder: "title" });
  const flow = [
    ["로컬 LLM (Gemma 4)", "틀", "“겨우 {VALUE} 정도 버텨요”", "white"],
    ["코드 렌더러", "값 + 유형", "월 230만 원 · 분명함", "white"],
    ["완성 문장", "정답 라벨 보장", "“겨우 월 230만 원 정도 버텨요” → 230", "crimson"],
  ];
  flow.forEach(([who, tag, ex, kind], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 1.7, 3.85, 1.75, kind, `gen-${i + 1}`);
    const on = kind === "crimson";
    txt(s, who, { x: x + 0.25, y: 1.85, w: 2.2, h: 0.4, fontSize: 16, bold: true, color: on ? C.background1 : C.text1, valign: "middle" });
    pill(s, tag, x + 2.45, 1.9, 1.2, { fill: on ? C.background1 : C.accent5, name: `gen-tag-${i}` });
    txt(s, ex, { x: x + 0.25, y: 2.4, w: 3.35, h: 0.9, fontSize: 15, color: on ? C.background1 : C.accent2, valign: "middle" });
    if (i < 2) arrow(s, x + 3.88, 2.575, 0.24, 0);
  });
  txt(s, "답변의 네 가지 유형 — 에이전트에게는 보이지 않습니다 (위 문장은 설명용 예시)", { x: 0.6, y: 3.7, w: 12.13, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
  const rows = [
    [HEAD("유형"), HEAD("예시"), HEAD("맞는 대응")],
    [cell("분명함", { bold: true }), cell("“월 230만 원이요”"), cell("규칙 해석기로 충분")],
    [cell("해석 어려움", { bold: true }), cell("“마흔다섯 살” · “연봉으로 치면 2,760만 원”"), cell("더 좋은 해석기로 다시 읽기")],
    [cell("애매함", { bold: true }), cell("“200에서 300만 원 사이”"), cell("다시 묻기")],
    [cell("회피·엉뚱함", { bold: true }), cell("“제 월급만 120만 원이에요”"), cell("다시 묻기")],
  ];
  s.addTable(rows, { x: 0.6, y: 4.2, w: 8.6, colW: [1.9, 4.2, 2.5], rowH: 0.48, border: BORDER, objectName: "answer-types" });
  card(s, 9.5, 4.2, 3.23, 2.4, "white", "corpus");
  txt(s, "3,888", { x: 9.75, y: 4.35, w: 2.8, h: 0.85, fontSize: 40, bold: true, color: C.accent1, valign: "middle" });
  txt(s, "답변 문장. 틀은 분할마다 따로 만들어 val·test에 섞이지 않게 했습니다.", { x: 9.75, y: 5.2, w: 2.8, h: 1.3, fontSize: 14, color: C.accent2 });
  s.addNotes("세 번째 단계는 시민의 답변입니다. LLM에게 숫자까지 쓰게 하면 정답이 무엇인지 보장할 수 없습니다. 그래서 Gemma 4는 '겨우 무엇 정도 버텨요' 같은 말투가 담긴 틀만 만들고, 숫자는 코드가 채웁니다. 그러면 모든 문장의 정답 라벨이 코드로 보장됩니다. 답변에는 네 가지 유형이 있습니다. 분명한 답, 해석이 어려운 답, 애매한 답, 회피하거나 엉뚱한 답입니다. 유형마다 맞는 대응이 다르고, 이 유형은 에이전트에게 보이지 않습니다. 이렇게 3,888문장을 만들었고, 틀은 분할마다 따로 만들었습니다.");
});

// 9 ── ④ 해석기 ───────────────────────────────────────────────────
add("s4parser", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("④ 해석기 3종: 어느 하나가 지배하지 않는다", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 5.9, 4.95, "parser-card");
  s.addChart(pres.ChartType.bar, [{ name: "정확도", labels: ["규칙 (비용 0)", "1.7B 모델 (0.01)", "8B 모델 (0.05)"], values: [0.602, 0.365, 0.709] }], {
    x: 0.8, y: 1.85, w: 5.5, h: 4.65, ...AX, barDir: "col", barGapWidthPct: 55, chartColors: [H.accent2, H.accent4, H.accent1],
    showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd", showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 1, valAxisLabelFormatCode: "0.0",
    showTitle: true, title: "해석이 어려운 답변에서의 정확도", objectName: "parser-chart" });
  const pts = [
    ["정형 숫자는 규칙", "출생연도·원 단위·연봉 환산: 규칙 0.98~1.00", "white"],
    ["자유 서술은 8B 모델", "취업·점유 형태·배우자: 8B 0.50~0.92, 규칙 0.08~0.50", "white"],
    ["로컬 LLM은 과신한다", "애매한 답의 44~51%를 틀린 값으로 확신", "white"],
  ];
  pts.forEach(([h, d, kind], i) => {
    const y = 1.7 + i * 1.12;
    card(s, 6.8, y, 5.93, 0.98, kind, `parser-pt-${i + 1}`);
    txt(s, h, { x: 7.05, y: y + 0.08, w: 5.5, h: 0.42, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: 7.05, y: y + 0.5, w: 5.5, h: 0.4, fontSize: 14, color: C.accent2, valign: "middle" });
  });
  card(s, 6.8, 5.08, 5.93, 1.57, "rose", "gng2");
  txt(s, [
    { text: "go/no-go 기준 2 미달 — 그래도 진행", options: { bold: true, fontSize: 15, breakLine: true, paraSpaceAfter: 4 } },
    { text: "8B − 규칙 +0.107 (기준 ≥ 0.15). 사전 규칙 위반으로 결론에 명시합니다. 출력은 모두 캐싱해 학습 중 LLM을 부르지 않습니다.", options: { fontSize: 14 } },
  ], { x: 7.05, y: 5.18, w: 5.5, h: 1.4, color: C.accent6, valign: "middle" });
  s.addNotes("네 번째 단계는 답변을 읽는 해석기입니다. 비용이 0인 규칙 해석기, 그리고 오픈소스 로컬 LLM인 Qwen3 1.7B 모델과 8B 모델, 이렇게 세 가지입니다. 모델은 성능 순위로 고르지 않았습니다. 답변을 만든 모델과 읽는 모델의 계열을 나눠서 순환을 막았고, 해석기는 같은 계열에서 크기만 다른 두 모델로 맞춰 차이가 크기에서만 나오게 했습니다. 그리고 16기가 노트북에서 로컬로 재현할 수 있어야 했습니다. 해석이 어려운 답변에서 정확도는 8B 모델 0.71, 규칙 0.60, 1.7B 모델 0.37이었습니다. 중요한 점은 어느 하나가 지배하지 않는다는 것입니다. 출생연도나 원 단위 같은 정형 숫자는 규칙이 거의 완벽하고, 취업이나 점유 형태 같은 자유 서술은 8B 모델이 훨씬 낫습니다. 그래서 상황에 따라 해석기를 고르는 라우팅이 필요합니다. 다만 로컬 LLM은 애매한 답의 절반 가까이를 틀린 값으로 확신했습니다. 사전에 정한 기준 2는 8B 모델과 규칙의 차이가 0.15 이상이어야 했는데 0.107로 미달이었고, 그래도 진행했다는 점을 밝혀 둡니다.");
});

// 10 ── ⑤ MDP ────────────────────────────────────────────────────
add("mdp", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("MDP 정의: 상태 · 행동 · 보상", { placeholder: "title" });
  const cols = [
    ["상태 (관측)", ["속성별 답변 이력과 해석기별 값·신뢰도", "해석기끼리 결과가 어긋나는지", "서비스별 판정: 참 · 거짓 · 모름", "지금 추천하면 기대 점수"]],
    ["행동 (매크로 6개)", ["다음 질문 (순서는 greedy가 정함)", "1.7B 모델로 다시 읽기", "8B 모델로 다시 읽기", "같은 것을 다시 묻기", "추천하고 종료 / 상담원 이관"]],
    ["보상", ["종료 시: (맞춘 서비스 − 잘못 추천 − 2 × 놓친 서비스) ÷ 자격 서비스 수", "질문 −0.02, 다시 묻기 −0.04", "1.7B 모델 −0.01, 8B 모델 −0.05"]],
  ];
  cols.forEach(([h, items], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 1.7, 3.85, 3.8, "white", `mdp-${i + 1}`);
    badge(s, i + 1, x + 0.28, 1.9);
    txt(s, h, { x: x + 0.85, y: 1.9, w: 2.85, h: 0.44, fontSize: 19, bold: true, color: C.accent1, valign: "middle" });
    txt(s, bullets(items, { paraSpaceAfter: 10 }), { x: x + 0.28, y: 2.55, w: 3.3, h: 2.85, fontSize: 15 });
  });
  card(s, 0.6, 5.75, 12.13, 0.9, "dark", "pomdp");
  txt(s, "부분 관측 — 실제 값은 보이지 않고, 해석기의 오답과 ‘판단 불가’가 그대로 섞여 들어옵니다", { x: 0.9, y: 5.75, w: 11.5, h: 0.9, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("세 번째 파트, MDP 설계입니다. 이 문제를 MDP로 정의했습니다. 상태에는 속성별 답변 이력과 해석기별 값과 신뢰도, 서비스별 판정, 그리고 지금 추천하면 얻을 기대 점수가 들어갑니다. 행동은 매크로 행동 여섯 개입니다. 다음 질문, 1.7B 또는 8B 로컬 LLM으로 다시 읽기, 다시 묻기, 추천, 이관입니다. 질문 순서 자체는 greedy 규칙이 정하고, 강화학습은 해석기 선택과 재확인, 멈춤을 배웁니다. 보상은 끝날 때 추천이 얼마나 맞았는지로 주고, 놓친 지원에는 두 배의 벌점을 줍니다. 질문과 해석에는 비용이 듭니다. 실제 값은 관측되지 않기 때문에 부분 관측 문제입니다.");
});

// 11 ── ⑥ 학습 ────────────────────────────────────────────────────
add("ladder", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("정답을 아는 축소판에서 알고리즘을 먼저 검증", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 7.0, 4.95, "ladder-card");
  const L = ["2천", "1만", "5만", "20만"];
  s.addChart(pres.ChartType.line, [
    { name: "DP 최적값", labels: L, values: [0.476, 0.476, 0.476, 0.476] },
    { name: "MC 제어", labels: L, values: [0.4265, 0.4669, 0.4739, 0.4755] },
    { name: "Sarsa", labels: L, values: [0.3743, 0.4385, 0.4681, 0.4701] },
    { name: "Q-learning", labels: L, values: [0.3562, 0.4431, 0.4599, 0.4646] },
    { name: "Dyna-Q", labels: L, values: [0.3259, 0.4104, 0.4508, 0.4601] },
  ], { x: 0.8, y: 1.85, w: 6.6, h: 4.65, ...AX, chartColors: [H.dk1, H.accent1, H.accent6, H.accent2, SLATE400], lineSize: 2.5, lineDataSymbolSize: 7,
    showTitle: true, title: "축소판: 학습 에피소드 수에 따른 탐욕 정책의 가치 (3 seed 평균)", showLegend: true, legendPos: "b",
    valAxisMinVal: 0.3, valAxisMaxVal: 0.5, valAxisLabelFormatCode: "0.00", showValue: false, objectName: "ladder-chart" });
  const pts = [
    ["계획: 모델을 알 때", "정책 반복(개선 4회)과 가치 반복(갱신 6회)이 최적값 0.4760과 정확히 일치"],
    ["표본 기반 제어: 모델을 모를 때", "20만 에피소드에서 갭 — MC 0.1%, Sarsa 1.3%, Q-learning 2.4%, Dyna-Q 3.4%"],
    ["예측이 틀린 곳", "모델로 가상 경험을 더하는 Dyna-Q가 가장 빠를 것이라 예측했지만 가장 느렸습니다"],
  ];
  pts.forEach(([h, d], i) => {
    const y = 1.7 + i * 1.25;
    card(s, 7.9, y, 4.83, 1.1, "white", `ladder-pt-${i + 1}`);
    txt(s, h, { x: 8.13, y: y + 0.08, w: 4.4, h: 0.38, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: 8.13, y: y + 0.46, w: 4.4, h: 0.6, fontSize: 13, color: C.accent2 });
  });
  card(s, 7.9, 5.45, 4.83, 1.2, "dark", "ladder-bridge");
  txt(s, "축소판은 속성 4개·서비스 6개의 표로 풀립니다. 본 환경은 관측이 589차원이라 함수 근사가 필요합니다.", { x: 8.13, y: 5.45, w: 4.4, h: 1.2, fontSize: 14, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("학습 파트입니다. 강화학습은 구현이 틀려도 결과가 나오기 때문에, 먼저 정답을 아는 축소판에서 알고리즘들을 검증했습니다. 속성 네 개, 서비스 여섯 개짜리 축소판은 모델을 알기 때문에 정책 반복과 가치 반복으로 정확히 풀 수 있고, 둘 다 최적값 0.476에 정확히 일치했습니다. 그다음 모델을 모른다고 가정하고 표본으로 학습하는 방법들을 돌렸습니다. 몬테카를로 제어, Sarsa, Q-learning, Dyna-Q 모두 20만 에피소드에서 최적값의 3.4퍼센트 이내로 수렴했습니다. 미리 적어 둔 예측 중 하나는 틀렸습니다. 모델로 가상 경험을 더하는 Dyna-Q가 가장 빠를 것이라고 봤는데 실제로는 가장 느렸습니다. 축소판은 표로 풀리지만 본 환경은 관측이 589차원이라 함수 근사가 필요합니다.");
});

// ── ⑥ 기법 선택 근거 ─────────────────────────────────────────────
add("why", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("왜 이 기법을 썼나", { placeholder: "title" });
  const c = (t, o = {}) => cell(t, { fontSize: 13, align: "left", ...o });
  const rows = [
    [HEAD("기법"), HEAD("우리 문제의 특성"), HEAD("근거")],
    [c("부분 관측 + model-free 근사", { bold: true }), c("실제 속성은 보이지 않고, 해석기 오류 모델을 모름 → 관측 요약 위에서 바로 학습"), c("Williams & Young 2007")],
    [c("DQN (off-policy)", { bold: true }), c("행동이 이산적이고, 캐시 환경이라 replay로 경험을 재사용하는 편이 표본 효율이 좋음 → PPO 제외"), c("Mnih et al. 2015")],
    [c("Double Q-learning", { bold: true }), c("보상이 대화 끝에만 오고 분산이 커서 Q 과대추정 위험"), c("van Hasselt et al. 2016")],
    [c("Dueling 구조", { bold: true }), c("‘계속 묻기’와 ‘다시 읽기’의 가치 차이가 작은 상태가 많음 → 상태 가치를 따로 학습"), c("Wang et al. 2016")],
    [c("행동 마스킹", { bold: true }), c("이미 물은 속성, 다시 읽을 답이 없는 경우 등 무효 행동이 많음"), c("Huang & Ontañón 2022")],
    [c("n-step 리턴 (n=3)", { bold: true }), c("종료 보상을 앞 단계로 빠르게 전파"), c("Sutton 1988 · Hessel et al. 2018")],
    [c("매크로 행동 (옵션)", { bold: true }), c("평면 98행동 학습 실패 → 질문 순서는 greedy에 맡겨 결정 수를 줄임"), c("Sutton, Precup & Singh 1999")],
    [c("축소판 DP 대조", { bold: true }), c("RL은 구현이 틀려도 결과가 나옴 → 정확한 최적값과 비교해 구현 검증"), c("정책 반복 · 가치 반복")],
    [c("시연 학습", { bold: true }), c("DQN이 좋은 정책을 못 찾음 → 손으로 쓴 정책의 시연과 마진 손실로 출발점을 줌"), c("Hester et al. 2018 (DQfD)")],
    [c("Actor-Critic", { bold: true }), c("확률적 정책이 스스로 탐색하고, 에피소드 리턴으로 정책을 직접 개선"), c("Williams 1992 · Schulman 2016")],
  ];
  s.addTable(rows, { x: 0.6, y: 1.7, w: 12.13, colW: [2.85, 6.38, 2.9], rowH: 0.43, border: BORDER, margin: [0.04, 0.12, 0.04, 0.12], objectName: "why-table" });
  s.addNotes("각 기법을 왜 골랐는지 근거를 정리했습니다. 실제 속성이 보이지 않고 해석기 오류 모델도 모르기 때문에, Williams와 Young의 방식처럼 부분 관측 문제로 보되 사후분포를 계산하지 않고 관측 요약 위에서 바로 학습했습니다. 행동이 이산적이고 해석 결과를 캐싱한 환경이라, replay로 경험을 재사용하는 DQN이 PPO보다 표본 효율이 좋다고 판단했습니다. 보상이 대화 끝에만 와서 분산이 크기 때문에 과대추정을 줄이는 Double Q-learning을, 행동 간 가치 차이가 작은 상태가 많아서 Dueling 구조를 썼습니다. 무효 행동이 많아 행동 마스킹을, 종료 보상을 빨리 전파하려고 n-step 리턴을 썼습니다. 평면 98행동이 실패한 뒤에는 옵션 이론에 따라 매크로 행동으로 바꿨고, 구현은 축소판에서 DP 최적값과 대조해 검증했습니다. 아래 두 줄은 뒤에서 설명드릴 개선 실험에 쓴 기법입니다. DQN이 좋은 정책을 못 찾았을 때 시연으로 출발점을 주는 방법과, 정책을 직접 학습하는 Actor-Critic입니다.");
});

// 12 ── ⑦ 평가 절차 ───────────────────────────────────────────────
add("evalproc", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("결론은 미리 정한 절차로만 낸다", { placeholder: "title" });
  const steps = [
    ["가설·판정 기준 커밋", "실행 전에 git에 커밋하고 푸시"],
    ["val로만 선택", "모델·하이퍼파라미터는 val에서만 고름"],
    ["test 1회 평가", "1만 가구, 평가 후 잠금 파일 생성"],
    ["코드가 판정", "verdict.py가 기준을 기계적으로 적용"],
    ["사후 분석도 등록", "추가 분석도 실행 전에 규칙을 커밋"],
  ];
  steps.forEach(([h, d], i) => {
    const x = 0.6 + i * 2.47;
    card(s, x, 1.75, 2.25, 2.6, i === 2 ? "crimson" : "white", `proc-${i + 1}`);
    const on = i === 2;
    badge(s, i + 1, x + 0.22, 1.95, on ? { fill: C.background1, color: C.accent1 } : {});
    txt(s, h, { x: x + 0.22, y: 2.55, w: 1.85, h: 0.75, fontSize: 16, bold: true, color: on ? C.background1 : C.text1 });
    txt(s, d, { x: x + 0.22, y: 3.3, w: 1.85, h: 0.95, fontSize: 14, color: on ? C.accent5 : C.accent2 });
    if (i < steps.length - 1) arrow(s, x + 2.27, 3.05, 0.19, 0);
  });
  const facts = [
    ["통계", "가구 단위 쌍체 bootstrap, 다중비교는 Holm"],
    ["불확실성의 단위", "가구가 아니라 답변 틀. 틀별 우세 · 동률 · 열세로 판정"],
    ["기록", "의사결정 로그와 자동 생성 판정 문서. 결과를 본 뒤 기준을 바꾸지 않음"],
  ];
  facts.forEach(([h, d], i) => {
    const y = 4.6 + i * 0.7;
    card(s, 0.6, y, 12.13, 0.6, "white", `fact-${i + 1}`);
    txt(s, h, { x: 0.85, y, w: 2.4, h: 0.6, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: 3.3, y, w: 9.2, h: 0.6, fontSize: 14, color: C.accent2, valign: "middle" });
  });
  s.addNotes("여섯 번째 파트, 평가입니다. 먼저 평가 절차입니다. 주관이 들어가지 않도록 다섯 단계를 지켰습니다. 가설과 판정 기준을 실행 전에 git에 커밋했고, 모델 선택은 val에서만 했습니다. test는 1만 가구로 딱 한 번 평가하고 잠금 파일을 만들어 다시 돌릴 수 없게 했습니다. 판정은 사람이 아니라 코드가 미리 정한 기준을 기계적으로 적용합니다. 결과를 본 뒤의 추가 분석도 실행 전에 규칙을 커밋했습니다. 통계는 가구 단위 쌍체 bootstrap을 썼는데, 나중에 보시겠지만 실제 불확실성의 단위는 가구가 아니라 답변 틀이었습니다. 이제 결과를 보겠습니다.");
});

// 13 ── 4. 결과: baseline ──────────────────────────────────────────
add("r_base", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("사전에 지정한 baseline보다는 높았다", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 7.3, 4.95, "test-card");
  const names = ["오라클 (상한)", "매크로 DQN", "임계값 cascade", "VoI 휴리스틱", "greedy", "모두 질문", "8B 모델 고정", "평면 DQN (98행동)"];
  const vals = [0.561, -0.279, -0.569, -0.572, -0.821, -0.898, -0.945, -1.101];
  s.addChart(pres.ChartType.bar, [{ name: "test 평균 보상", labels: names, values: vals }], {
    x: 0.8, y: 1.85, w: 6.9, h: 4.65, ...AX, barDir: "bar", barGapWidthPct: 45,
    chartColors: [SLATE400, H.accent1, H.accent2, H.accent2, H.accent2, H.accent2, H.accent2, H.accent4],
    catAxisOrientation: "maxMin", catAxisLabelPos: "low", valAxisHidden: true, valGridLine: { style: "none" },
    showValue: true, dataLabelFormatCode: "+0.00;-0.00", showLegend: false,
    showTitle: true, title: "test 평균 보상 (1만 가구, DQN은 5 seed 평균)", objectName: "test-chart" });
  card(s, 8.2, 1.7, 4.53, 2.3, "white", "stat");
  txt(s, "19 / 19", { x: 8.45, y: 1.8, w: 4.0, h: 0.95, fontSize: 54, bold: true, color: C.accent1, valign: "middle" });
  txt(s, "test의 답변 틀 19개 모두에서 DQN이 사전 baseline 3종보다 높았습니다 (임계값 cascade 대비 +0.12 ~ +1.04)", { x: 8.45, y: 2.8, w: 4.05, h: 1.15, fontSize: 14, color: C.accent2 });
  card(s, 8.2, 4.25, 4.53, 2.4, "rose", "h1");
  txt(s, "그러나 사전 가설 H1은 미달", { x: 8.45, y: 4.4, w: 4.05, h: 0.45, fontSize: 16, bold: true, color: C.accent6, valign: "middle" });
  txt(s, bullets(["가설: 같은 정확도에서 비용 절감", "실제: 해석 비용 0.070 대 0.060", "이득은 정밀도에서 (0.67 → 0.82)"]), { x: 8.45, y: 4.95, w: 4.05, h: 1.6, fontSize: 14, color: C.accent6 });
  s.addNotes("test 결과입니다. test 1만 가구에서 매크로 DQN의 평균 보상은 마이너스 0.28로, 사전에 지정한 규칙 baseline들보다 높았습니다. 답변 틀 단위로 쪼개 봐도 19개 틀 전부에서 높았습니다. 다만 사전에 세운 가설은 같은 정확도에서 비용을 줄인다는 것이었는데, 실제로는 비용이 줄지 않아 가설은 미달입니다. 이득은 정밀도에서 나왔습니다. 그리고 처음 설계한 평면 DQN은 가장 낮았습니다. 이 결과만 보면 강화학습이 성공한 것처럼 보이지만, 다음 슬라이드부터 보실 내용 때문에 그렇게 결론 내릴 수 없습니다.");
});

// 14 ── 4. 결과: 배운 것 ───────────────────────────────────────────
add("r_behavior", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("DQN이 배운 것: 못 읽으면 다시 묻기", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 7.6, 4.95, "behavior-card");
  const labels = ["분명함", "해석 어려움", "애매함", "회피·엉뚱함"];
  s.addChart(pres.ChartType.bar, [
    { name: "매크로 DQN", labels, values: [0.13, 0.38, 0.43, 0.46] },
    { name: "임계값 cascade", labels, values: [0.0, 0.07, 0.18, 0.44] },
  ], { x: 0.8, y: 1.85, w: 7.2, h: 4.65, ...AX, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
    chartColors: [H.accent1, H.accent2], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd",
    showLegend: true, legendPos: "b", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0",
    showTitle: true, title: "답변 유형별로 다시 물어본 비율 (val 2,000가구)", objectName: "behavior-chart" });
  card(s, 8.5, 1.7, 4.23, 2.55, "white", "learned");
  txt(s, "유형을 보지 않고 배운 행동", { x: 8.75, y: 1.85, w: 3.75, h: 0.45, fontSize: 16, bold: true, color: C.accent1, valign: "middle" });
  txt(s, "답변 유형은 정책에게 보이지 않습니다. 해석기끼리 어긋나는지, ‘판단 불가’가 나왔는지만 보고 문제 있는 답변을 약 3배 더 자주 다시 물었습니다.", { x: 8.75, y: 2.38, w: 3.75, h: 1.8, fontSize: 14, color: C.accent2 });
  card(s, 8.5, 4.45, 4.23, 2.2, "rose", "but");
  txt(s, "방향은 맞았다. 충분했을까?", { x: 8.75, y: 4.6, w: 3.75, h: 0.45, fontSize: 16, bold: true, color: C.accent6, valign: "middle" });
  txt(s, "에피소드당 다시 묻기는 DQN 2.1회. 같은 일을 더 철저히 하는 단순한 규칙은 3.8회였습니다.", { x: 8.75, y: 5.13, w: 3.75, h: 1.45, fontSize: 14, color: C.accent6 });
  s.addNotes("학습된 DQN이 무엇을 배웠는지 봤습니다. 답변 유형은 정책에게 보이지 않습니다. 그런데도 분명한 답변은 13퍼센트만 다시 묻고, 해석이 어렵거나 애매한 답변은 40퍼센트 안팎으로 다시 물었습니다. 임계값 규칙은 해석이 어려운 답변을 거의 다시 묻지 않습니다. 즉 DQN은 못 읽으면 다시 묻는다는 방향을 스스로 찾았습니다. 문제는 이것이 충분했느냐입니다.");
});

// 15 ── 4. 결과: 핵심 ──────────────────────────────────────────────
add("r_simple", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("더 강한 비교 대상을 세워 DQN의 약점을 찾았다", { placeholder: "title" });
  const stats = [
    ["−0.189", "튜닝한 규칙", "못 읽으면 다시 묻기. LLM은 쓰지 않음", "crimson"],
    ["−0.243", "손으로 쓴 매크로 정책", "DQN과 똑같은 행동만 사용", "white"],
    ["−0.443", "매크로 DQN", "5 seed 평균", "white"],
  ];
  stats.forEach(([n, h, d, kind], i) => {
    const x = 0.6 + i * 4.14;
    const on = kind === "crimson";
    card(s, x, 1.7, 3.85, 1.7, kind, `stat-${i + 1}`);
    txt(s, n, { x: x + 0.28, y: 1.76, w: 3.3, h: 0.85, fontSize: 40, bold: true, color: on ? C.background1 : (i === 2 ? C.accent3 : C.accent1), valign: "middle" });
    txt(s, h, { x: x + 0.28, y: 2.58, w: 3.3, h: 0.38, fontSize: 16, bold: true, color: on ? C.background1 : C.text1, valign: "middle" });
    txt(s, d, { x: x + 0.28, y: 2.96, w: 3.3, h: 0.38, fontSize: 14, color: on ? C.accent5 : C.accent2, valign: "middle" });
  });
  const rows = [
    [HEAD("재확인 비용"), HEAD("평가 틀"), HEAD("규칙"), HEAD("손으로 쓴 매크로"), HEAD("DQN"), HEAD("차이 중 회복")],
    [cell("0.04"), cell("train"), cell("−0.252"), cell("−0.362"), cell("−0.548"), cell("63%", { bold: true, color: C.accent1 })],
    [cell("0.04"), cell("val"), cell("−0.189"), cell("−0.243"), cell("−0.443"), cell("79%", { bold: true, color: C.accent1 })],
    [cell("0.1"), cell("train"), cell("−0.517"), cell("−0.542"), cell("−0.699"), cell("86%", { bold: true, color: C.accent1 })],
    [cell("0.1"), cell("val"), cell("−0.417"), cell("−0.423"), cell("−0.604"), cell("97%", { bold: true, color: C.accent1 })],
  ];
  s.addTable(rows, { x: 0.6, y: 3.65, w: 8.3, colW: [1.35, 1.05, 1.2, 2.1, 1.1, 1.5], rowH: 0.44, border: BORDER, objectName: "express-table" });
  card(s, 9.15, 3.65, 3.58, 2.2, "dark", "takeaway");
  txt(s, [
    { text: "행동 공간은 충분했습니다. DQN이 찾지 못했습니다.", options: { bold: true, fontSize: 16, color: C.background1, breakLine: true, paraSpaceAfter: 8 } },
    { text: "기본 비용에서는 다시 물을 대상을 속성 하나로 묶은 설계도 일부 기여 (val 0.05, train 0.11)", options: { fontSize: 14, color: C.accent4 } },
  ], { x: 9.38, y: 3.77, w: 3.15, h: 1.98 });
  txt(s, "val 탐색 결과입니다 (보고용 2,000가구, 재확인 비용 0.04). 튜닝한 규칙은 test에서 평가하지 않았고, 틀 집합이 바뀌어도 유지되는지는 검증하지 못했습니다.", { x: 0.6, y: 6.1, w: 12.13, h: 0.55, fontSize: 12, color: C.accent3 });
  s.addNotes("이 슬라이드가 발표의 핵심입니다. 사전에 지정한 baseline이 약했던 것은 아닌지 확인하려고, 규칙을 train에서 격자 탐색으로 튜닝했습니다. 그렇게 고른 규칙은 아주 단순합니다. 규칙 해석기가 못 읽으면 다시 묻고, LLM은 쓰지 않습니다. 이 규칙이 val에서 마이너스 0.19로 DQN의 마이너스 0.44보다 높았습니다. 다음으로 이 규칙을 DQN의 행동 공간으로 표현할 수 있는지 확인했습니다. DQN과 똑같은 행동만 쓰는 정책을 손으로 썼더니 마이너스 0.24가 나왔습니다. 규칙과 DQN의 차이 중 63에서 97퍼센트를 회복합니다. 즉 행동 공간은 충분했는데 DQN이 그 정책을 찾지 못한 것입니다. 다만 기본 비용에서는 다시 물을 대상을 속성 하나로 묶은 행동 설계도 일부 기여했습니다. 이 비교는 val에서 한 탐색 결과입니다.");
});

// 16 ── 4. 결과: 재확인 비용 ───────────────────────────────────────
add("r_cost", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("다시 묻기가 비싸져도 DQN이 앞서지 못했다", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 7.6, 4.3, "cost-card");
  const labels = ["0.04", "0.1", "0.2", "0.4", "0.8"];
  s.addChart(pres.ChartType.line, [
    { name: "수준별로 튜닝한 규칙", labels, values: [-0.189, -0.417, -1.066, -0.458, -0.458] },
    { name: "매크로 DQN (5 seed)", labels, values: [-0.443, -0.604, -0.672, -0.809, -0.867] },
  ], { x: 0.8, y: 1.85, w: 7.2, h: 4.0, ...AX, chartColors: [H.accent2, H.accent1], lineSize: 3, lineDataSymbolSize: 8,
    showTitle: true, title: "재확인 비용에 따른 val 평균 보상", showLegend: true, legendPos: "b", catAxisLabelPos: "low",
    valAxisMinVal: -1.2, valAxisMaxVal: 0, valAxisLabelFormatCode: "0.0", showValue: false, objectName: "cost-chart" });
  txt(s, "수준마다 규칙 121개 설정을 train에서 다시 튜닝했습니다. DQN은 재튜닝 없이 5 seed, 20만 스텝의 마지막 체크포인트입니다. val 탐색 결과입니다.", { x: 0.6, y: 6.1, w: 7.6, h: 0.55, fontSize: 12, color: C.accent3 });
  const rows = [
    [HEAD("재확인 비용"), HEAD("판정")],
    [cell("0.04"), cell("규칙 우세")],
    [cell("0.1"), cell("우열 불명")],
    [cell("0.2"), cell("DQN 우세", { bold: true, color: C.accent1 })],
    [cell("0.4"), cell("규칙 우세")],
    [cell("0.8 (스트레스)"), cell("규칙 우세")],
  ];
  s.addTable(rows, { x: 8.5, y: 1.7, w: 4.23, colW: [2.0, 2.23], rowH: 0.42, border: BORDER, objectName: "verdict-table" });
  card(s, 8.5, 4.4, 4.23, 2.25, "white", "overall");
  txt(s, "전체 판정 (실행 전에 정한 규칙)", { x: 8.75, y: 4.53, w: 3.75, h: 0.42, fontSize: 14, bold: true, color: C.accent1, valign: "middle" });
  txt(s, "0.2에서만 DQN이 높았습니다. 이웃 수준에서는 반대였으므로 고립된 한 점, 탐색적 신호로만 읽습니다.", { x: 8.75, y: 5.0, w: 3.75, h: 1.55, fontSize: 16, bold: true });
  s.addNotes("앞의 결과에서 다시 묻기가 너무 싸다는 문제가 보였습니다. 기본 설정에서 다시 묻는 비용이 8B 모델보다 쌉니다. 그래서 다시 묻는 비용을 다섯 단계로 올려 가며 실험했습니다. 수준마다 규칙을 다시 튜닝했고, DQN도 다시 학습했습니다. 예측과 판정 규칙은 실행 전에 커밋했습니다. 결과는, 다섯 수준 중 0.2 한 곳에서만 DQN이 높았습니다. 이웃한 수준에서는 반대였기 때문에, 미리 정한 규칙에 따라 고립된 한 점으로만 읽습니다. 그리고 이 한 점도 다음 슬라이드에서 보실 이유로 설명됩니다.");
});

// 17 ── 4. 결과: 틀 변동 ───────────────────────────────────────────
add("r_flip", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("답변 틀이 바뀌면 순위가 뒤집힌다", { placeholder: "title" });
  const stat = [["0.004", "train 틀에서 1위와 4위 규칙의 보상 차이"], ["0.61", "val 틀에서 벌어진 차이. 순위도 뒤집혔습니다"]];
  stat.forEach(([n, d], i) => {
    const y = 1.7 + i * 2.05;
    card(s, 0.6, y, 3.9, 1.85, i === 0 ? "white" : "crimson", `flip-${i + 1}`);
    txt(s, n, { x: 0.85, y: y + 0.1, w: 3.4, h: 0.95, fontSize: 48, bold: true, color: i === 0 ? C.accent3 : C.background1, valign: "middle" });
    txt(s, d, { x: 0.85, y: y + 1.05, w: 3.4, h: 0.7, fontSize: 14, color: i === 0 ? C.accent2 : C.accent5 });
  });
  chartCard(s, 4.8, 1.7, 7.93, 3.9, "flip-card");
  const labels = ["train 틀", "val 틀"];
  s.addChart(pres.ChartType.bar, [
    { name: "train 1위 규칙: 1.7B 모델 → 다시 묻기", labels, values: [-1.018, -1.066] },
    { name: "train 4위 규칙: 못 읽을 때만 8B 모델", labels, values: [-1.022, -0.458] },
  ], { x: 5.0, y: 1.85, w: 7.53, h: 3.6, ...AX, barDir: "col", barGrouping: "clustered", barGapWidthPct: 70,
    chartColors: [SLATE400, H.accent1], showValue: true, dataLabelFormatCode: "0.000", dataLabelPosition: "outEnd", catAxisLabelPos: "low",
    showLegend: true, legendPos: "b", valAxisMinVal: -1.4, valAxisMaxVal: 0, valAxisLabelFormatCode: "0.0",
    showTitle: true, title: "재확인 비용 0.2: 같은 두 규칙의 보상", objectName: "flip-chart" });
  card(s, 0.6, 5.85, 12.13, 0.8, "dark", "unit");
  txt(s, "불확실성의 단위는 가구가 아니라 답변 틀입니다. val·test의 틀은 속성당 2~10개뿐이라 우열을 확정할 수 없습니다.", { x: 0.9, y: 5.85, w: 11.5, h: 0.8, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("0.2에서 왜 DQN이 이겼는지 들여다봤습니다. train에서 상위 규칙들의 보상은 0.004 차이로 붙어 있었습니다. 1위로 뽑힌 규칙은 val에서 마이너스 1.07로 나빴고, 4위였던 규칙은 val에서 마이너스 0.46으로 DQN보다 높았습니다. 즉 DQN이 좋아서가 아니라 근소한 차이로 뽑힌 규칙이 val에서 운이 나빴던 것입니다. 더 중요한 점은, 같은 규칙인데 답변 틀 묶음이 바뀌면 보상이 0.5 넘게 달라진다는 것입니다. 가구는 1만 개여도 답변 틀은 속성당 두 개에서 열 개뿐입니다. 불확실성의 단위는 가구가 아니라 틀이고, 이 틀 수로는 우열을 확정할 수 없습니다.");
});

// 18 ── 4. 결과: 원인 진단 ─────────────────────────────────────────
add("r_diag", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("원인은 비용 수준에 따라 달랐다", { placeholder: "title" });
  const rows = [
    [HEAD("재확인 비용"), HEAD("train 규칙"), HEAD("train DQN"), HEAD("val 규칙"), HEAD("val DQN"), HEAD("읽기")],
    [cell("0.04"), cell("−0.252"), cell("−0.548"), cell("−0.189"), cell("−0.443"), cell("학습 문제", { bold: true, color: C.accent6 })],
    [cell("0.1"), cell("−0.517"), cell("−0.699"), cell("−0.417"), cell("−0.604"), cell("학습 문제", { bold: true, color: C.accent6 })],
    [cell("0.2"), cell("−0.975"), cell("−0.809"), cell("−1.066"), cell("−0.672"), cell("규칙 선택의 운")],
    [cell("0.4"), cell("−1.048"), cell("−0.919"), cell("−0.458"), cell("−0.809"), cell("틀 이동", { bold: true, color: C.accent1 })],
    [cell("0.8"), cell("−1.048"), cell("−0.925"), cell("−0.458"), cell("−0.867"), cell("틀 이동", { bold: true, color: C.accent1 })],
  ];
  s.addTable(rows, { x: 0.6, y: 1.7, w: 8.0, colW: [1.35, 1.25, 1.25, 1.25, 1.25, 1.65], rowH: 0.44, border: BORDER, objectName: "diag-table" });
  card(s, 0.6, 4.6, 8.0, 2.05, "white", "two-causes");
  txt(s, [
    { text: "다시 묻기가 쌀 때 — 학습 문제. ", options: { bold: true, color: C.accent6 } },
    { text: "DQN이 자기가 학습한 틀에서도 규칙보다 낮습니다.", options: { breakLine: true, paraSpaceAfter: 8 } },
    { text: "다시 묻기가 비쌀 때 — 틀 이동. ", options: { bold: true, color: C.accent1 } },
    { text: "train에서는 DQN이 높지만 val에서 뒤집힙니다. ‘못 읽을 때만 8B 모델’ 규칙이 train 틀 −1.05, val 틀 −0.46입니다." },
  ], { x: 0.85, y: 4.7, w: 7.5, h: 1.85, fontSize: 16, valign: "middle", paraSpaceAfter: 6 });
  card(s, 8.9, 1.7, 3.83, 4.95, "dark", "explanations");
  txt(s, "가능한 설명 (확정은 아님)", { x: 9.15, y: 1.85, w: 3.35, h: 0.45, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  const ex = [
    ["로컬 LLM 해석기의 과신", "애매한 답의 44~51%를 틀린 값으로 확신"],
    ["비용 구조", "기본 설정에서 다시 묻기(0.04)가 8B 모델(0.05)보다 쌈"],
    ["DQN의 탐색·최적화", "같은 행동만 쓰는 손으로 쓴 정책이 차이의 63~97%를 회복"],
  ];
  ex.forEach(([h, d], i) => {
    const y = 2.5 + i * 1.38;
    badge(s, i + 1, 9.15, y);
    txt(s, h, { x: 9.72, y, w: 2.85, h: 0.44, fontSize: 14, bold: true, color: C.background1, valign: "middle" });
    txt(s, d, { x: 9.72, y: y + 0.46, w: 2.85, h: 0.85, fontSize: 14, color: C.accent4 });
  });
  s.addNotes("val에서 DQN이 낮은 이유가 학습 실패인지, 틀이 달라서인지를 구분하려고 train 틀에서도 평가했습니다. 결과는 비용 수준에 따라 갈립니다. 다시 묻기가 쌀 때는 DQN이 자기가 학습한 틀에서도 규칙보다 낮습니다. 학습 문제입니다. 다시 묻기가 비쌀 때는 train에서는 DQN이 높은데 val에서 뒤집힙니다. 8B 모델에 맡기는 규칙이 train 틀에서는 나쁘고 val 틀에서는 좋았기 때문입니다. 가능한 설명은 세 가지인데, 원인으로 확정한 것은 아닙니다. 로컬 LLM 해석기가 애매한 답을 확신하고 틀리게 읽는다는 점, 다시 묻기가 LLM보다 싸게 설정됐다는 점, 그리고 DQN의 탐색과 최적화 문제입니다. train 평가는 DQN이 학습한 데이터 위에서 한 것이라 DQN에 유리하다는 점도 감안해야 합니다.");
});

// 19 ── 5. 결론과 한계 ─────────────────────────────────────────────
add("concl", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("결론: 좋은 해석기와 다시 묻기로, 지원 10개 중 9개 이상을 찾는다", { placeholder: "title" });
  const bars = [["처음 학습한 DQN", 0.72, "72%"], ["규칙만 + 다시 묻기", 0.83, "83%"], ["Actor-Critic (로컬 해석기)", 0.92, "92%"], ["상용 해석기 + 다시 묻기", 0.94, "94%"]];
  card(s, 0.6, 1.7, 6.9, 2.75, "white", "found-card");
  txt(s, "받을 수 있는 지원 중 찾아낸 비율", { x: 0.85, y: 1.78, w: 6.4, h: 0.38, fontSize: 15, bold: true, valign: "middle" });
  bars.forEach(([name, v, label], i) => {
    const y = 2.22 + i * 0.53;
    const on = i >= 2;
    txt(s, name, { x: 0.85, y, w: 2.55, h: 0.42, fontSize: 13, bold: on, color: on ? C.accent1 : C.accent2, valign: "middle" });
    s.addShape(pres.ShapeType.roundRect, { x: 3.45, y: y + 0.06, w: 3.1, h: 0.3, rectRadius: 0.15, fill: { color: C.background2 }, line: { color: C.background2, width: 0 }, objectName: `found-track-${i}` });
    s.addShape(pres.ShapeType.roundRect, { x: 3.45, y: y + 0.06, w: 3.1 * v, h: 0.3, rectRadius: 0.15, fill: { color: on ? C.accent1 : SLATE400 }, line: { color: on ? C.accent1 : SLATE400, width: 0 }, objectName: `found-bar-${i}` });
    txt(s, label, { x: 6.62, y, w: 0.75, h: 0.42, fontSize: 15, bold: true, color: on ? C.accent1 : C.accent2, valign: "middle" });
  });
  const facts = [["90%", "추천의 정확도", "상용 해석기 + 다시 묻기. Actor-Critic은 82%"], ["1.4회", "대화당 다시 묻기", "규칙만 쓰면 3.8회"]];
  facts.forEach(([n, h, d], i) => {
    const x = 7.75 + i * 2.55;
    card(s, x, 1.7, 2.43, 2.75, "white", `fact-${i + 1}`);
    txt(s, n, { x: x + 0.2, y: 1.85, w: 2.1, h: 0.8, fontSize: 30, bold: true, color: C.accent1, valign: "middle" });
    txt(s, h, { x: x + 0.2, y: 2.7, w: 2.1, h: 0.4, fontSize: 15, bold: true, valign: "middle" });
    txt(s, d, { x: x + 0.2, y: 3.12, w: 2.1, h: 1.1, fontSize: 12.5, color: C.accent3 });
  });
  card(s, 0.6, 4.65, 12.13, 0.85, "crimson", "rl-line");
  txt(s, "강화학습은 해석기가 부정확할 때 빈틈을 메웠고, 해석기가 좋아지자 단순한 규칙으로 충분했습니다", { x: 0.9, y: 4.65, w: 11.5, h: 0.85, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  const cols = [
    ["쓰임새", "신청 전 안내. 받을 가능성이 있는 지원을 대화로 좁혀 주고, 최종 판정은 담당자가 합니다.", C.accent1],
    ["아직 아닌 것", "합성 가구와 생성한 답변에서만 확인했습니다. 실제 서비스에서는 개인정보를 외부 모델에 보내도 되는지부터 따져야 합니다.", C.accent3],
  ];
  cols.forEach(([h, d, col], i) => {
    const x = 0.6 + i * 6.22;
    card(s, x, 5.7, 5.91, 0.95, "white", `closing-${i + 1}`);
    txt(s, h, { x: x + 0.25, y: 5.7, w: 1.45, h: 0.95, fontSize: 14, bold: true, color: col, valign: "middle" });
    txt(s, d, { x: x + 1.7, y: 5.7, w: 4.05, h: 0.95, fontSize: 12.5, color: C.text1, valign: "middle" });
  });
  s.addNotes("결론입니다. 받을 수 있는 지원 가운데 찾아낸 비율이, 처음 학습한 DQN은 72퍼센트, 규칙만 쓰고 다시 물으면 83퍼센트, Actor-Critic은 92퍼센트, 상용 해석기에 다시 묻기를 붙이면 94퍼센트였습니다. 추천의 정확도도 90퍼센트로 가장 높았고, 다시 묻는 횟수는 가장 적었습니다. 정리하면, 강화학습은 해석기가 부정확할 때 그 빈틈을 메웠고, 해석기가 좋아지자 단순한 규칙으로 충분했습니다. 이 에이전트의 쓰임새는 신청 전 안내입니다. 받을 가능성이 있는 지원을 대화로 좁혀 주고, 최종 판정은 담당자가 합니다. 아직은 합성 데이터에서만 확인했고, 실제 서비스에서는 개인정보를 외부 모델에 보내도 되는지부터 따져야 합니다.");
});

add("lessons", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("배운 것과 다음 단계", { placeholder: "title" });
  txt(s, "이 프로젝트에서 배운 것", { x: 0.6, y: 1.65, w: 5.9, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
  txt(s, "다음 단계", { x: 6.83, y: 1.65, w: 5.9, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
  const learned = [
    ["전제를 가장 먼저 검증해야 한다", "해석기를 고르는 문제를 풀었지만, 더 좋은 해석기를 쓰자 문제 자체가 달라졌습니다. 로컬 모델로만 시작한 것이 가장 큰 아쉬움입니다"],
    ["해석기는 ‘모른다’고 말할 줄 알아야 한다", "틀린 값을 확신하는 비율이 로컬 8B는 51%, 상용 모델은 3%였습니다. 이 차이가 다시 묻기의 효과를 갈랐습니다"],
    ["강한 비교 대상이 약점을 드러낸다", "단순한 규칙을 제대로 세우고 나서야 DQN의 문제를 찾았고, 시연 학습과 Actor-Critic으로 고칠 수 있었습니다"],
  ];
  const next = [
    ["상용 해석기 환경에서 다시 학습", "지금은 단순 규칙만 평가했습니다. 그 환경에서 강화학습이 규칙을 넘는지, 답변 틀을 늘린 새 test로 확인"],
    ["사람의 말로 검증", "생성한 답변의 정답 라벨에 의심스러운 것이 있었습니다. 사람이 쓴 답변 100개와 2인 맹검 판정으로 확인"],
    ["실제 상담에 가깝게", "개인정보 제약 아래 쓸 수 있는 모델에서도 같은 성질이 나오는지 보고, 서비스를 34개에서 50개 이상으로 확대"],
  ];
  [[learned, 0.6, false], [next, 6.83, true]].forEach(([items, x0, isNext]) => {
    items.forEach(([h, d], i) => {
      const y = 2.15 + i * 1.52;
      card(s, x0, y, 5.9, 1.37, "white", `${isNext ? "next" : "learn"}-${i + 1}`);
      badge(s, i + 1, x0 + 0.22, y + 0.22, isNext ? { fill: C.text2 } : {});
      txt(s, h, { x: x0 + 0.85, y: y + 0.18, w: 4.85, h: 0.44, fontSize: 15, bold: true, valign: "middle" });
      txt(s, d, { x: x0 + 0.85, y: y + 0.62, w: 4.85, h: 0.7, fontSize: 12.5, color: C.accent2 });
    });
  });
  s.addNotes("배운 것은 세 가지입니다. 첫째, 전제를 가장 먼저 검증해야 합니다. 해석기를 고르는 문제를 풀었지만, 더 좋은 해석기를 쓰자 문제 자체가 달라졌습니다. 둘째, 해석기는 모른다고 말할 줄 알아야 합니다. 틀린 값을 확신하는 비율의 차이가 다시 묻기의 효과를 갈랐습니다. 셋째, 강한 비교 대상을 세워야 약점이 보입니다. 다음 단계는, 상용 해석기 환경에서 강화학습을 다시 학습해 단순한 규칙을 넘는지 확인하고, 사람이 직접 쓴 답변으로 검증하고, 개인정보 제약 아래에서 쓸 수 있는 모델로 넓히는 것입니다. 감사합니다.");
});

// 20 ── 5. 향후 연구 ───────────────────────────────────────────────
add("future", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("향후 연구", { placeholder: "title" });
  const items = [
    ["답변 틀을 늘린 새 평가 세트에서 확증", "지금 모든 비교의 병목입니다. Actor-Critic의 결과를 새 test에서 한 번만 평가해 확인"],
    ["Actor-Critic 안정화", "seed 편차를 줄이기: 더 긴 학습, 엔트로피 일정, 신뢰 영역 방식의 갱신"],
    ["확률적 이탈을 환경에 넣기", "다시 묻기가 쌓이면 대화가 끊겨 남은 보상을 잃는 구조. 고정 비용보다 현실적입니다"],
    ["계획과의 비교 · 행동 설계 완화", "본 환경에서 탐색 기반 계획(MCTS)과 비교, 다시 물을 대상을 속성 하나로 묶지 않기"],
  ];
  items.forEach(([h, d], i) => {
    const y = 1.7 + i * 1.25;
    card(s, 0.6, y, 8.1, 1.08, "white", `future-${i + 1}`);
    badge(s, i + 1, 0.85, y + 0.32);
    txt(s, h, { x: 1.5, y: y + 0.12, w: 7.0, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d, { x: 1.5, y: y + 0.54, w: 7.0, h: 0.46, fontSize: 14, color: C.accent2, valign: "middle" });
  });
  card(s, 9.0, 1.7, 3.73, 4.83, "dark", "repo");
  txt(s, "재현 자료", { x: 9.28, y: 1.9, w: 3.2, h: 0.45, fontSize: 18, bold: true, color: C.accent4, valign: "middle" });
  txt(s, bullets(["코드와 실행 기록: github.com/lh922j/RL-project", "사전에 고정한 규칙: configs/posthoc.yaml", "의사결정 로그: docs/decision_log.md", "자동 생성 판정 문서: docs/verdict.md", "개선 실험 결과: docs/rl_extension.md", "테스트 98개"]), { x: 9.28, y: 2.5, w: 3.2, h: 3.9, fontSize: 14, color: C.background1 });
  s.addNotes("향후 연구는 우선순위 순으로 네 가지입니다. 첫째, 답변 틀 수를 늘린 새 평가 세트를 만들어 Actor-Critic의 결과를 한 번만 평가해 확증하는 것입니다. 둘째, Actor-Critic의 seed 편차를 줄이는 것입니다. 셋째, 사용자 이탈을 확률적으로 환경에 넣는 것입니다. 넷째, 본 환경에서 탐색 기반 계획과 비교하고 매크로 행동의 제약을 푸는 것입니다. 코드와 사전에 고정한 규칙, 의사결정 로그는 모두 저장소에 있습니다.");
});

// ── 6. 참고문헌 ───────────────────────────────────────────────────
add("refs", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("참고문헌", { placeholder: "title" });
  const papers = [
    "Golovin & Krause. Adaptive Submodularity. JAIR 42, 2011",
    "Golovin, Krause & Ray. Near-Optimal Bayesian Active Learning with Noisy Observations. NeurIPS 2010",
    "Javdani et al. Near Optimal Bayesian Active Learning for Decision Making. AISTATS 2014",
    "Janisch, Pevný & Lisý. Classification with Costly Features Using Deep RL. AAAI 2019",
    "Krale, Simão & Jansen. Act-Then-Measure. ICAPS 2023",
    "Williams & Young. POMDPs for Spoken Dialog Systems. Computer Speech & Language 21(2), 2007",
    "Hu et al. Uncertainty of Thoughts. NeurIPS 2024",
    "Chen, Zaharia & Zou. FrugalGPT. arXiv:2305.05176, 2023",
    "Ong et al. RouteLLM. ICLR 2025",
    "Mnih et al. Human-level Control through Deep RL. Nature 518, 2015",
    "van Hasselt, Guez & Silver. Deep RL with Double Q-learning. AAAI 2016",
    "Wang et al. Dueling Network Architectures for Deep RL. ICML 2016",
    "Huang & Ontañón. A Closer Look at Invalid Action Masking. FLAIRS 2022",
    "Sutton. Learning to Predict by the Methods of Temporal Differences. Machine Learning 3, 1988",
    "Hessel et al. Rainbow: Combining Improvements in Deep RL. AAAI 2018",
    "Sutton, Precup & Singh. Between MDPs and Semi-MDPs. Artificial Intelligence 112, 1999",
    "Hester et al. Deep Q-learning from Demonstrations. AAAI 2018",
    "Williams. Simple Statistical Gradient-Following Algorithms for Connectionist RL. Machine Learning 8, 1992",
    "Schulman et al. High-Dimensional Continuous Control Using Generalized Advantage Estimation. ICLR 2016",
  ];
  card(s, 0.6, 1.7, 7.6, 4.95, "white", "papers");
  txt(s, "논문", { x: 0.85, y: 1.8, w: 3, h: 0.38, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
  txt(s, papers.map((t, i) => ({ text: `[${i + 1}] ${t}`, options: { breakLine: i < papers.length - 1, paraSpaceAfter: 2 } })), { x: 0.85, y: 2.2, w: 7.15, h: 4.4, fontSize: 11, color: C.accent2 });
  const data = [
    "한국사회보장정보원. 중앙부처 복지서비스 OpenAPI (data.go.kr/data/15090532)",
    "NVIDIA. Nemotron-Personas-Korea v1.0 (Hugging Face)",
    "보건복지부. 2026년도 기준 중위소득",
    "국토교통부. 2024년도 주거실태조사",
    "국가데이터처·한국은행·금융감독원. 가계금융복지조사",
    "국가데이터처. 2025년 출생통계",
    "뉴시스(2022.9.5). 복지멤버십 1년간 944만 명 가입, 65만 가구 혜택",
    "서울신문(2022.8.25). 아는 사람만 받는 복지",
    "다음 뉴스(2026.5.12). 복지급여 신청 안 해도 자동 지급",
  ];
  card(s, 8.5, 1.7, 4.23, 4.95, "white", "data-src");
  txt(s, "데이터 · 자료", { x: 8.75, y: 1.8, w: 3, h: 0.38, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
  txt(s, data.map((t, i) => ({ text: t, options: { breakLine: i < data.length - 1, paraSpaceAfter: 4 } })), { x: 8.75, y: 2.22, w: 3.8, h: 4.35, fontSize: 12, color: C.accent2 });
  s.addNotes("마지막으로 참고문헌입니다. 왼쪽은 관련 연구와 기법 근거로 인용한 논문이고, 오른쪽은 사용한 데이터와 배경에서 인용한 자료입니다. 코드와 사전 등록 기록은 모두 저장소에 있습니다. 감사합니다.");
});

// ══ RL 중심 재구성에서 추가한 슬라이드 ══════════════════════════════════════
add("mdp_action", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("행동 설계: 평면 98개에서 매크로 6개로", { placeholder: "title" });
  card(s, 0.6, 1.7, 3.6, 3.15, "tint", "flat98");
  txt(s, "평면 행동 98개", { x: 0.85, y: 1.82, w: 3.1, h: 0.42, fontSize: 17, bold: true, valign: "middle" });
  txt(s, bullets(["질문 12 (속성마다)", "다시 묻기 12", "다시 읽기 72 (속성 12 × 답변 3 × 해석기 2)", "추천 · 이관 2"], { paraSpaceAfter: 6 }), { x: 0.85, y: 2.3, w: 3.15, h: 1.75, fontSize: 14, color: C.accent2 });
  txt(s, "학습 실패: 이관으로 도피, 턴 상한까지 반복", { x: 0.85, y: 4.1, w: 3.15, h: 0.65, fontSize: 13, bold: true, color: C.accent6 });
  arrow(s, 4.25, 3.27, 0.3, 0, H.accent1);
  const c = (t, o = {}) => cell(t, { fontSize: 13, align: "left", ...o });
  const rows = [
    [HEAD("매크로 행동"), HEAD("하는 일")],
    [c("다음 질문", { bold: true }), c("greedy가 고른, 남은 서비스를 가장 많이 가르는 속성을 질문")],
    [c("1.7B 모델로 다시 읽기", { bold: true }), c("초점 속성의 최근 답변을 1.7B 로컬 LLM으로 재해석")],
    [c("8B 모델로 다시 읽기", { bold: true }), c("초점 속성의 최근 답변을 8B 로컬 LLM으로 재해석")],
    [c("다시 묻기", { bold: true }), c("초점 속성을 한 번 더 질문")],
    [c("추천 / 이관", { bold: true }), c("추천 집합을 내고 종료 / 상담원에게 넘김")],
  ];
  s.addTable(rows, { x: 4.6, y: 1.7, w: 8.13, colW: [2.75, 5.38], rowH: 0.52, border: BORDER, margin: [0.04, 0.12, 0.04, 0.12], objectName: "macro-table" });
  const pts = [
    ["초점 속성", "이미 물은 속성 중 (미결정 서비스 의존도) × (0.5 + 해석 불확실성)이 가장 큰 것"],
    ["행동 마스킹", "물을 것이 없으면 질문 잠금, 이미 쓴 해석기 잠금, 답변 3개가 차면 다시 묻기 잠금"],
    ["RL이 맡은 결정", "질문 순서는 greedy에 맡기고, 정책은 해석기 선택 · 다시 묻기 · 멈춤을 학습"],
  ];
  pts.forEach(([h, d], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 5.1, 3.85, 1.55, "white", `macro-pt-${i + 1}`);
    txt(s, h, { x: x + 0.25, y: 5.2, w: 3.35, h: 0.4, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: x + 0.25, y: 5.62, w: 3.35, h: 0.95, fontSize: 13, color: C.accent2 });
  });
  s.addNotes("행동 설계입니다. 처음에는 모든 기본 행동을 그대로 쓰는 평면 행동 공간이었습니다. 질문 열두 개, 다시 묻기 열두 개, 속성과 답변과 해석기 조합으로 다시 읽기 일흔두 개, 그리고 추천과 이관까지 아흔여덟 개입니다. 이 공간에서는 학습이 실패했습니다. 이관으로 도피하거나 턴 상한까지 같은 행동을 반복했습니다. 그래서 매크로 행동 여섯 개로 줄였습니다. 질문 순서는 greedy 규칙이 정하고, 다시 읽기와 다시 묻기는 초점 속성 하나에만 겁니다. 초점 속성은 이미 물은 속성 중에서 아직 결정되지 않은 서비스가 많이 의존하고 해석이 불확실한 것입니다. 무효인 행동은 마스킹으로 잠급니다. 결과적으로 강화학습이 맡는 결정은 해석기 선택, 다시 묻기, 멈춤입니다.");
});

add("mdp_reward", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("보상 설계와 추천 규칙", { placeholder: "title" });
  card(s, 0.6, 1.7, 7.3, 1.75, "dark", "reward-formula");
  pill(s, "종료 보상", 0.85, 1.88, 1.1, { fill: C.accent1, color: C.background1, name: "rw-pill" });
  txt(s, "R = ( 맞춘 서비스 − λfp · 잘못 추천 − λfn · 놓친 서비스 ) ÷ 자격 서비스 수", { x: 0.85, y: 2.28, w: 6.85, h: 0.6, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  txt(s, "λfp = 1, λfn = 2 — 받을 수 있는 지원을 놓치는 쪽을 두 배로 벌점", { x: 0.85, y: 2.88, w: 6.85, h: 0.45, fontSize: 14, color: C.accent4, valign: "middle" });
  card(s, 0.6, 3.65, 7.3, 3.0, "white", "threshold");
  txt(s, "추천 규칙의 유도 (모든 정책이 같은 규칙을 씀)", { x: 0.85, y: 3.77, w: 6.8, h: 0.42, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
  txt(s, [
    { text: "자격이 있을 확률이 p인 서비스 하나에 대해", options: { breakLine: true, paraSpaceAfter: 6 } },
    { text: "추천하면 기대 이득  p − (1 − p) · λfp", options: { breakLine: true, bold: true } },
    { text: "추천하지 않으면  − p · λfn", options: { breakLine: true, bold: true, paraSpaceAfter: 8 } },
    { text: "따라서 p > λfp ÷ (1 + λfp + λfn) = 0.25 이면 추천합니다. 판정이 ‘모름’인 서비스는 train 가구의 기저율을 p로 씁니다.", options: {} },
  ], { x: 0.85, y: 4.25, w: 6.8, h: 2.3, fontSize: 14, color: C.text1 });
  const rows = [
    [HEAD("행동"), HEAD("비용")],
    [cell("질문"), cell("0.02")],
    [cell("다시 묻기"), cell("0.04")],
    [cell("1.7B 모델 다시 읽기"), cell("0.01")],
    [cell("8B 모델 다시 읽기"), cell("0.05")],
    [cell("상담원 이관"), cell("1.5")],
  ];
  s.addTable(rows, { x: 8.2, y: 1.7, w: 4.53, colW: [2.9, 1.63], rowH: 0.44, border: BORDER, objectName: "cost-table" });
  card(s, 8.2, 4.55, 4.53, 2.1, "white", "episode-rules");
  txt(s, "에피소드 조건", { x: 8.45, y: 4.65, w: 4.0, h: 0.4, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
  txt(s, bullets(["최대 30턴, 속성당 답변 3개까지", "할인율 0.99", "학습 시 보상에 0.25를 곱함 (상수 배라 최적 정책은 같음)"], { paraSpaceAfter: 4 }), { x: 8.45, y: 5.08, w: 4.05, h: 1.5, fontSize: 13, color: C.accent2 });
  s.addNotes("보상 설계입니다. 종료 보상은 맞춘 서비스에서 잘못 추천과 놓친 서비스를 빼고 자격 서비스 수로 나눈 값입니다. 받을 수 있는 지원을 놓치는 것이 더 큰 손실이라고 보고 놓친 쪽에 두 배의 벌점을 줬습니다. 추천 규칙은 이 보상에서 바로 유도됩니다. 자격이 있을 확률이 p인 서비스를 추천할 때와 하지 않을 때의 기대 이득을 비교하면, p가 0.25보다 크면 추천하는 것이 최적입니다. 이 규칙은 강화학습과 모든 비교 정책이 똑같이 씁니다. 그래서 정책 간 차이는 정보를 어떻게 모았느냐에서만 나옵니다. 행동마다 비용이 있고, 이관은 1.5입니다. 에피소드는 최대 30턴이고, 학습할 때는 보상에 0.25를 곱했는데 상수 배라 최적 정책은 바뀌지 않습니다.");
});

add("hyper", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("DQN 구성과 학습 시행착오", { placeholder: "title" });
  const c = (t, o = {}) => cell(t, { fontSize: 13, ...o });
  const rows = [
    [HEAD("항목"), HEAD("값")],
    [c("신경망"), c("은닉층 256 × 2, Dueling (가치 + 이점)")],
    [c("타깃 계산"), c("Double DQN, n-step 3, 할인율 0.99")],
    [c("타깃망 갱신"), c("Polyak 평균 0.005")],
    [c("학습률 · 배치"), c("1e-4 (Adam) · 128")],
    [c("Replay 버퍼"), c("10만 전이")],
    [c("탐색"), c("ε 1.0 → 0.05, 4만~6만 스텝에 걸쳐 감소")],
    [c("손실"), c("Huber, 기울기 클리핑 10")],
    [c("학습량"), c("20만 환경 스텝, 5 seed")],
  ];
  s.addTable(rows, { x: 0.6, y: 1.7, w: 5.9, colW: [1.9, 4.0], rowH: 0.52, border: BORDER, margin: [0.04, 0.1, 0.04, 0.1], objectName: "hyper-table" });
  const trials = [
    ["학습률 3e-4에서 발산", "TD 손실이 커지며 무너짐 → 1e-4로 낮추고 보상 스케일 0.25, n-step 리턴 적용"],
    ["평면 98행동 실패", "이관으로 도피하거나 턴 상한까지 반복 → 매크로 6행동으로 재설계"],
    ["이관 비용 0.5에서 ‘항상 이관’이 최적", "어떤 정책도 못 이김 → 1.5로 조정 (val 근거)"],
    ["학습 때 잠근 이관이 평가에서 열림", "에이전트 가드레일이 잡아낸 버그 → 평가에서도 같은 마스크 적용"],
  ];
  trials.forEach(([h, d], i) => {
    const y = 1.7 + i * 1.25;
    card(s, 6.8, y, 5.93, 1.1, "white", `trial-${i + 1}`);
    badge(s, i + 1, 7.02, y + 0.33);
    txt(s, h, { x: 7.65, y: y + 0.1, w: 4.9, h: 0.4, fontSize: 15, bold: true, valign: "middle" });
    txt(s, d, { x: 7.65, y: y + 0.5, w: 4.9, h: 0.55, fontSize: 13, color: C.accent2 });
  });
  s.addNotes("본 환경의 DQN 구성입니다. 은닉층 256 두 개에 Dueling 구조를 얹었고, Double DQN과 3-step 리턴으로 타깃을 계산합니다. 학습률은 1e-4, replay 버퍼는 10만 전이, 탐색은 입실론을 1에서 0.05까지 줄였습니다. 이 구성에 이르기까지 시행착오가 네 번 있었습니다. 처음 학습률 3e-4에서는 손실이 발산해서 학습률을 낮추고 보상 스케일과 n-step 리턴을 넣었습니다. 평면 98행동은 학습에 실패해서 매크로 행동으로 다시 설계했습니다. 이관 비용이 0.5일 때는 항상 이관하는 것이 최적이 돼서 1.5로 올렸습니다. 그리고 학습 때 잠근 이관 행동이 평가에서 열리는 버그를 가드레일이 잡아서 고쳤습니다.");
});

add("sweep", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("보상을 바꾸면 정책이 따라 움직인다", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 5.95, 3.95, "lfn-card");
  s.addChart(pres.ChartType.line, [
    { name: "재현율", labels: ["1", "2", "4"], values: [0.724, 0.763, 0.842] },
    { name: "정밀도", labels: ["1", "2", "4"], values: [0.867, 0.834, 0.748] },
  ], { x: 0.8, y: 1.85, w: 5.55, h: 3.65, ...AX, chartColors: [H.accent1, H.accent2], lineSize: 3, lineDataSymbolSize: 8,
    showTitle: true, title: "놓친 지원의 벌점 λfn에 따른 DQN의 재현율 · 정밀도", showLegend: true, legendPos: "b",
    showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "t", valAxisMinVal: 0.6, valAxisMaxVal: 1, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0", objectName: "lfn-chart" });
  chartCard(s, 6.78, 1.7, 5.95, 3.95, "h-card");
  s.addChart(pres.ChartType.bar, [{ name: "이관률", labels: ["1.0", "1.5", "2.0"], values: [1.0, 0.476, 0.258] }], {
    x: 6.98, y: 1.85, w: 5.55, h: 3.65, ...AX, barDir: "col", barGapWidthPct: 70, chartColors: [H.accent1],
    showTitle: true, title: "이관 비용에 따른 DQN의 이관률", showLegend: false, showValue: true, dataLabelFormatCode: "0%",
    dataLabelPosition: "outEnd", valAxisMinVal: 0, valAxisMaxVal: 1.2, valAxisLabelFormatCode: "0%", objectName: "h-chart" });
  card(s, 0.6, 5.85, 12.13, 0.8, "dark", "sweep-sum");
  txt(s, "벌점을 키우면 놓치지 않는 쪽으로, 이관이 비싸지면 스스로 해결하는 쪽으로 — 정책이 보상 설계에 반응합니다 (val 탐색)", { x: 0.9, y: 5.85, w: 11.5, h: 0.8, fontSize: 15, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("학습이 보상을 제대로 따라가는지 확인한 결과입니다. 왼쪽은 놓친 지원의 벌점을 1, 2, 4로 바꿔 가며 다시 학습한 것입니다. 벌점이 커질수록 재현율이 0.72에서 0.84로 오르고 정밀도는 내려갑니다. 놓치지 않는 쪽으로 정책이 움직인 것입니다. 같은 조건에서 임계값 규칙의 재현율은 변하지 않습니다. 오른쪽은 이관 비용입니다. 1.0에서는 모든 대화를 이관하고, 1.5에서는 절반, 2.0에서는 4분의 1만 이관합니다. 보상 설계를 바꾸면 정책이 그 방향으로 따라 움직인다는 것을 보여 줍니다. 모두 val에서 본 탐색 결과입니다.");
});

add("fix_dqn", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("진단을 고치다: 시연을 주자 DQN이 회복했다", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 7.3, 4.95, "fix-card");
  s.addChart(pres.ChartType.bar, [{ name: "val 평균 보상", labels: ["튜닝한 규칙", "DQN + 시연 + 마진", "교사 정책", "DQN + 시연 버퍼", "기존 DQN", "DQN + 탐색 변경"], values: [-0.189, -0.222, -0.243, -0.279, -0.443, -0.462] }], {
    x: 0.8, y: 1.85, w: 6.9, h: 4.65, ...AX, barDir: "bar", barGapWidthPct: 45,
    chartColors: [H.accent2, H.accent1, H.accent2, H.accent4, SLATE400, SLATE400],
    catAxisOrientation: "maxMin", catAxisLabelPos: "low", valAxisHidden: true, valAxisMinVal: -0.62, valAxisMaxVal: 0, valGridLine: { style: "none" },
    showValue: true, dataLabelFormatCode: "+0.000;-0.000", showLegend: false,
    showTitle: true, title: "val 평균 보상 (2,000가구, DQN은 5 seed 평균)", objectName: "fix-chart" });
  const pts = [
    ["진단", "DQN은 자기 행동 공간 안의 더 좋은 정책(교사)을 찾지 못했다"],
    ["처방", "교사 정책의 시연 2만 전이를 고정 버퍼에 두고, 시연 행동의 Q가 더 높도록 마진 손실을 추가"],
    ["결과", "−0.443 → −0.222. 교사보다 +0.021 [+0.013, +0.030]. seed 편차 −0.208 ~ −0.243"],
    ["대조", "탐색 일정만 바꾸면 효과 없음. 시연 버퍼만 넣으면 절반 회복"],
  ];
  pts.forEach(([h, d], i) => {
    const y = 1.7 + i * 1.25;
    card(s, 8.2, y, 4.53, 1.1, i === 2 ? "crimson" : "white", `fix-pt-${i + 1}`);
    const on = i === 2;
    txt(s, h, { x: 8.43, y: y + 0.07, w: 4.1, h: 0.36, fontSize: 14, bold: true, color: on ? C.background1 : C.accent1, valign: "middle" });
    txt(s, d, { x: 8.43, y: y + 0.43, w: 4.1, h: 0.62, fontSize: 13, color: on ? C.background1 : C.accent2 });
  });
  s.addNotes("앞에서 DQN이 자기 행동 공간 안에 있는 더 좋은 정책을 찾지 못했다고 진단했습니다. 이 진단이 맞는지 실제로 고쳐 봤습니다. 손으로 쓴 매크로 정책을 교사로 삼아 시연 2만 전이를 고정 버퍼에 넣고, 시연에서 고른 행동의 가치가 다른 행동보다 높아지도록 마진 손실을 더했습니다. 그 결과 val 보상이 마이너스 0.44에서 마이너스 0.22로 올라 교사 수준을 회복했고, 교사보다도 조금 높았습니다. seed 다섯 개의 편차도 가장 작았습니다. 대조 실험으로 탐색 일정만 바꾼 경우는 효과가 없었고, 시연 버퍼만 넣은 경우는 절반쯤 회복했습니다. 즉 탐색을 더 하는 것으로는 풀리지 않았고, 좋은 출발점을 주자 풀렸습니다. 이 실험은 앞의 결과를 본 뒤에 설계한 val 탐색입니다.");
});

add("curves", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("학습 곡선: 세 방법의 진행", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 8.0, 4.95, "curve-card");
  const L = ["5만", "10만", "15만", "20만"];
  s.addChart(pres.ChartType.line, [
    { name: "Actor-Critic", labels: L, values: [-0.134, -0.132, -0.054, -0.115] },
    { name: "DQN + 시연 + 마진", labels: L, values: [-0.333, -0.318, -0.306, -0.301] },
    { name: "기존 DQN", labels: L, values: [-0.587, -0.433, -0.336, -0.381] },
  ], { x: 0.8, y: 1.85, w: 7.6, h: 4.65, ...AX, chartColors: [H.accent1, H.accent6, SLATE400], lineSize: 3, lineDataSymbolSize: 8,
    showTitle: true, title: "환경 스텝에 따른 val 보상 (학습 중 기록, 200가구, 5 seed 평균)", showLegend: true, legendPos: "b",
    valAxisMinVal: -0.7, valAxisMaxVal: 0, valAxisLabelFormatCode: "0.0", showValue: false, catAxisLabelPos: "low", objectName: "curve-chart" });
  const pts = [
    ["Actor-Critic", "5만 스텝에 이미 높은 수준. 이후 seed에 따라 오르내림"],
    ["DQN + 시연", "사전학습으로 교사 수준에서 출발해 거의 평평하게 유지"],
    ["기존 DQN", "15만 스텝까지 오르다 내려감. 20만 스텝에서도 가장 낮음"],
  ];
  pts.forEach(([h, d], i) => {
    const y = 1.7 + i * 1.3;
    card(s, 8.9, y, 3.83, 1.15, "white", `curve-pt-${i + 1}`);
    txt(s, h, { x: 9.13, y: y + 0.08, w: 3.4, h: 0.38, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: 9.13, y: y + 0.46, w: 3.4, h: 0.62, fontSize: 13, color: C.accent2 });
  });
  txt(s, "학습 중 기록용 가구는 최종 보고용 2,000가구와 다른 표본입니다. 체크포인트 선택에는 쓰지 않았습니다 (마지막 스텝 고정).", { x: 8.9, y: 5.65, w: 3.83, h: 1.0, fontSize: 12, color: C.accent3 });
  s.addNotes("세 방법의 학습 곡선입니다. 5만 스텝마다 val 200가구에서 기록한 값이고 seed 다섯 개의 평균입니다. Actor-Critic은 5만 스텝에 이미 높은 수준에 도달하고 그 뒤로는 seed에 따라 오르내립니다. 시연을 준 DQN은 사전학습 덕분에 교사 수준에서 출발해 거의 평평하게 유지됩니다. 기존 DQN은 15만 스텝까지 오르다가 다시 내려가고, 끝까지 가장 낮습니다. 이 기록용 가구는 최종 보고에 쓴 2,000가구와 다른 표본이고, 체크포인트를 고르는 데는 쓰지 않았습니다.");
});

add("episode", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("실제 에피소드 따라가기: 67세 1인 가구", { placeholder: "title" });
  const c = (t, o = {}) => cell(t, { fontSize: 12.5, align: "left", ...o });
  const k = (t, col) => c(t, { bold: true, color: col || C.text1, align: "center" });
  const rows = [
    [HEAD("턴"), HEAD("행동"), HEAD("시민의 답"), HEAD("해석 결과"), HEAD("보상")],
    [k("1"), c("질문: 소득"), c("“한 달에 110만 원 정도 꾸준히 들어옵니다.”"), c("규칙: 110만 원"), k("−0.02")],
    [k("2–3"), c("질문: 가구원 수, 자녀"), c("1인 가구라 자동 확정"), c("1명 · 자녀 없음"), k("−0.04")],
    [k("4"), c("질문: 나이"), c("“이제는 만 67세이지.”"), c("규칙: 67세"), k("−0.02")],
    [k("5–6"), c("질문: 취업, 주거"), c("“지금은 쉬고 있습니다.” · “저희가 소유한 집입니다.”"), c("미취업 · 자가"), k("−0.04")],
    [k("7"), c("질문: 배우자"), c("“저희는 각자의 삶을 살아가고 있어요.”"), c("규칙: 판단 불가", { bold: true, color: C.accent1 }), k("−0.02")],
    [k("8–9", C.accent1), c("다시 묻기 × 2", { bold: true, color: C.accent1 }), c("“네, 혼자 지내고 있습니다.”"), c("규칙: 판단 불가", { bold: true, color: C.accent1 }), k("−0.08")],
    [k("10", C.accent1), c("1.7B 모델로 다시 읽기", { bold: true, color: C.accent1 }), c("(같은 답변)"), c("1.7B: ‘함께 산다’ — 오독"), k("−0.01")],
    [k("11", C.accent1), c("추천하고 종료", { bold: true, color: C.accent1 }), c("자격 서비스 11개를 모두 맞춤, 잘못 추천 0"), c("—"), k("+1.00", C.accent1)],
  ];
  s.addTable(rows, { x: 0.6, y: 1.7, w: 12.13, colW: [0.8, 2.6, 4.9, 2.73, 1.1], rowH: 0.44, border: BORDER, margin: [0.03, 0.1, 0.03, 0.1], objectName: "episode-table" });
  card(s, 0.6, 5.85, 12.13, 0.8, "dark", "episode-sum");
  txt(s, "에피소드 보상 +0.77. 못 읽으면 다시 묻고, 그래도 안 되면 싼 해석기를 쓴 뒤 추천으로 마무리합니다", { x: 0.9, y: 5.85, w: 11.5, h: 0.8, fontSize: 15, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("학습된 Actor-Critic 정책이 실제로 어떻게 움직이는지, val의 한 가구로 따라가 보겠습니다. 67세 1인 가구입니다. 소득, 나이, 취업, 주거는 규칙 해석기가 바로 읽었습니다. 일곱 번째 턴에서 배우자와 함께 사느냐고 묻자 '저희는 각자의 삶을 살아가고 있어요'라는 답이 왔고, 규칙 해석기는 판단 불가를 냈습니다. 정책은 두 번 다시 물었고, '네, 혼자 지내고 있습니다'라는 답도 규칙 해석기는 읽지 못했습니다. 그러자 비용이 가장 싼 1.7B 모델로 다시 읽었습니다. 여기서 1.7B 모델은 함께 산다고 잘못 읽었습니다. 하지만 정책은 거기서 멈추고 추천했고, 자격 서비스 열한 개를 모두 맞췄습니다. 로컬 LLM 해석기의 오독이 실제로 일어난다는 점과, 정책이 비용을 따져 가며 다시 묻기와 해석기 선택, 멈춤을 조합한다는 점을 함께 보여 주는 사례입니다.");
});

add("ac", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("Actor-Critic: 정책을 직접 학습하자 규칙을 넘었다", { placeholder: "title" });
  const stats = [["−0.094", "Actor-Critic", "5 seed 평균", "crimson"], ["−0.189", "튜닝한 규칙", "못 읽으면 다시 묻기", "white"], ["−0.443", "기존 DQN", "5 seed 평균", "white"]];
  stats.forEach(([n, h, d, kind], i) => {
    const x = 0.6 + i * 2.62;
    const on = kind === "crimson";
    card(s, x, 1.7, 2.45, 1.7, kind, `ac-stat-${i + 1}`);
    txt(s, n, { x: x + 0.2, y: 1.76, w: 2.1, h: 0.8, fontSize: 32, bold: true, color: on ? C.background1 : (i === 2 ? C.accent3 : C.accent2), valign: "middle" });
    txt(s, h, { x: x + 0.2, y: 2.55, w: 2.1, h: 0.36, fontSize: 15, bold: true, color: on ? C.background1 : C.text1, valign: "middle" });
    txt(s, d, { x: x + 0.2, y: 2.9, w: 2.1, h: 0.36, fontSize: 13, color: on ? C.accent5 : C.accent3, valign: "middle" });
  });
  const rows = [
    [HEAD("에피소드당"), HEAD("규칙"), HEAD("Actor-Critic")],
    [cell("놓친 지원"), cell("0.60"), cell("0.29", { bold: true, color: C.accent1 })],
    [cell("잘못 추천"), cell("0.37"), cell("0.72")],
    [cell("맞춘 지원"), cell("2.86"), cell("3.17", { bold: true, color: C.accent1 })],
    [cell("대화 턴"), cell("12.4"), cell("14.1")],
  ];
  s.addTable(rows, { x: 0.6, y: 3.65, w: 7.69, colW: [2.69, 2.5, 2.5], rowH: 0.46, border: BORDER, objectName: "ac-table" });
  txt(s, "val 보고용 2,000가구, 재확인 비용 0.04, 20만 스텝의 마지막 체크포인트. 앞의 결과를 본 뒤에 설계한 탐색 실험입니다.", { x: 0.6, y: 6.05, w: 7.69, h: 0.6, fontSize: 12, color: C.accent3 });
  card(s, 8.6, 1.7, 4.13, 2.35, "white", "ac-how");
  txt(s, "구성", { x: 8.85, y: 1.8, w: 3.6, h: 0.38, fontSize: 15, bold: true, color: C.accent1, valign: "middle" });
  txt(s, bullets(["마스킹한 확률적 정책 + 가치 기준선", "이점 추정은 GAE (λ 0.95)", "엔트로피 보너스 0.01, 학습률 5e-4", "시연 없이 처음부터 학습"], { paraSpaceAfter: 3 }), { x: 8.85, y: 2.2, w: 3.7, h: 1.8, fontSize: 13, color: C.accent2 });
  card(s, 8.6, 4.25, 4.13, 2.4, "rose", "ac-caveat");
  txt(s, "확증까지 남은 것", { x: 8.85, y: 4.35, w: 3.6, h: 0.38, fontSize: 15, bold: true, color: C.accent6, valign: "middle" });
  txt(s, bullets(["seed별 +0.058 ~ −0.292로 편차가 큼", "답변 틀 기준: 우세 1 · 동률 13 · 열세 2", "규칙보다 낮은 가구가 더 많음 (1,263 대 735). 큰 실수를 줄여 얻은 평균"], { paraSpaceAfter: 3 }), { x: 8.85, y: 4.75, w: 3.7, h: 1.85, fontSize: 13, color: C.accent6 });
  s.addNotes("다음으로 가치 기반이 아닌 방법을 시도했습니다. 정책을 직접 학습하는 Actor-Critic입니다. 마스킹한 확률적 정책에 가치 기준선을 두고, 시연 없이 처음부터 학습했습니다. 결과는 예상과 달랐습니다. 저는 표본 효율이 낮아서 DQN보다 못할 것이라고 미리 적어 뒀는데, 실제로는 val 평균 보상이 마이너스 0.09로 기존 DQN은 물론 튜닝한 규칙의 마이너스 0.19보다도 높았습니다. 정책이 무엇을 다르게 했는지 보면, 놓친 지원이 가구당 0.60개에서 0.29개로 절반이 됐습니다. 대신 대화가 조금 길어지고 잘못 추천이 늘었습니다. 놓친 지원에 두 배 벌점을 준 보상 설계와 일치하는 방향입니다. 다만 이것을 강화학습의 승리라고 확정하지는 않았습니다. seed에 따른 편차가 크고, 답변 틀 단위로 보면 대부분 동률이며, 가구 수로 세면 규칙보다 낮은 가구가 더 많습니다. 소수 가구에서 큰 실수를 줄여서 얻은 평균입니다.");
});


add("rank", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("종합: Actor-Critic이 세 조건 모두에서 가장 높았다", { placeholder: "title" });
  const c = (t, o = {}) => cell(t, { fontSize: 13, ...o });
  const hi = { bold: true, color: C.accent1 };
  const rows = [
    [HEAD("방법"), HEAD("val 보상"), HEAD("규칙 대비"), HEAD("읽기")],
    [c("Actor-Critic (10 seed)", { ...hi, align: "left" }), c("−0.078", hi), c("+0.111 [+0.062, +0.162]"), c("평균은 규칙보다 높음. 틀 기준 승 5 · 무 6 · 패 5로 불명", { align: "left" })],
    [c("튜닝한 규칙", { align: "left" }), c("−0.189"), c("—"), c("못 읽으면 다시 묻기", { align: "left" })],
    [c("DQN + 시연 + 마진", { bold: true, align: "left" }), c("−0.222"), c("−0.033"), c("교사 수준 회복. seed 편차 가장 작음", { align: "left" })],
    [c("교사 정책 (손으로 쓴 매크로)", { align: "left" }), c("−0.243"), c("−0.054"), c("DQN과 같은 행동만 사용", { align: "left" })],
    [c("DQN + 시연 버퍼", { align: "left" }), c("−0.279"), c("−0.090"), c("절반 회복", { align: "left" })],
    [c("기존 DQN", { align: "left" }), c("−0.443"), c("−0.254"), c("좋은 정책을 찾지 못함", { align: "left" })],
  ];
  s.addTable(rows, { x: 0.6, y: 1.7, w: 12.13, colW: [3.4, 1.4, 2.7, 4.63], rowH: 0.4, border: BORDER, margin: [0.03, 0.12, 0.03, 0.12], objectName: "rank-table" });
  txt(s, "Actor-Critic을 다른 재확인 비용에서도 확인 (사후 추가)", { x: 0.6, y: 4.62, w: 7.4, h: 0.38, fontSize: 15, bold: true, valign: "middle" });
  const rows2 = [
    [HEAD("재확인 비용"), HEAD("Actor-Critic"), HEAD("튜닝한 규칙"), HEAD("기존 DQN"), HEAD("틀별 승/무/패")],
    [c("0.04"), c("−0.078", hi), c("−0.189"), c("−0.443"), c("5 / 6 / 5")],
    [c("0.1"), c("−0.336", hi), c("−0.417"), c("−0.604"), c("1 / 16 / 1")],
    [c("0.2"), c("−0.445", hi), c("−1.066 (다른 규칙 −0.458)"), c("−0.672"), c("18 / 0 / 0")],
  ];
  s.addTable(rows2, { x: 0.6, y: 5.05, w: 7.4, colW: [1.2, 1.35, 2.35, 1.1, 1.4], rowH: 0.4, border: BORDER, margin: [0.02, 0.06, 0.02, 0.06], objectName: "followup-table" });
  card(s, 8.3, 4.62, 4.43, 2.03, "crimson", "rank-sum");
  txt(s, [
    { text: "세 수준 모두에서 Actor-Critic이 기존 DQN보다 높고, 평균은 규칙 이상입니다.", options: { bold: true, fontSize: 14, breakLine: true, paraSpaceAfter: 5 } },
    { text: "0.2의 큰 차이는 뽑힌 규칙이 val에서 나빴던 탓입니다. val에서 가장 좋았던 규칙(−0.458)과는 동률입니다.", options: { fontSize: 12.5, color: C.accent5 } },
  ], { x: 8.52, y: 4.67, w: 4.0, h: 1.93, color: C.background1, valign: "middle" });
  s.addNotes("지금까지의 방법을 한 표로 모았습니다. 재확인 비용 0.04, val 2,000가구 기준입니다. 기존 DQN은 마이너스 0.44로 가장 낮았습니다. 시연 버퍼를 넣으면 절반 회복하고, 시연 사전학습과 마진 손실까지 넣으면 교사 정책 수준을 회복합니다. Actor-Critic은 우연인지 확인하려고 seed를 열 개로 늘렸는데, 평균 마이너스 0.08로 튜닝한 규칙보다 높았고 열 개 중 여덟 개가 규칙 이상이었습니다. 다른 재확인 비용에서도 확인했습니다. 0.1에서도 평균이 규칙보다 높았고, 0.2에서는 차이가 크게 났습니다. 다만 0.2의 큰 차이는 train에서 뽑힌 규칙이 val에서 나빴기 때문이고, val에서 가장 좋았던 규칙과 비교하면 동률입니다. 그리고 답변 틀 단위로 보면 0.04와 0.1에서는 대부분 동률이라, 미리 정한 기준으로는 우열 불명입니다. 정리하면, 세 수준 모두에서 Actor-Critic은 기존 DQN보다 뚜렷이 높고, 평균으로는 규칙 이상입니다. 이 추가 검증은 첫 결과를 본 뒤에 넣은 것입니다.");
});

// ══ 10분 버전 전용 ═══════════════════════════════════════════════════
add("toc_short", "CONTENT", (s) => {
  s.addText("목차", { placeholder: "title" });
  const toc = [
    ["목적", "왜 이 문제인가", "무엇을 만들고, 무엇을 확인하려 했나"],
    ["방법론", "어떻게 풀었나", "MDP 설계 · 환경 구축 · 알고리즘 검증과 학습"],
    ["결과", "무엇을 얻었나", "test 결과 · 진단과 개선 · 전제 재검증 · 결론과 다음 단계"],
  ];
  toc.forEach(([h, q, d], i) => {
    const y = 1.75 + i * 1.65;
    card(s, 0.6, y, 12.13, 1.45, "white", `toc-${i + 1}`);
    txt(s, String(i + 1).padStart(2, "0"), { x: 0.95, y, w: 1.1, h: 1.45, fontSize: 36, bold: true, color: C.accent1, valign: "middle" });
    txt(s, h, { x: 2.15, y, w: 2.4, h: 1.45, fontSize: 26, bold: true, valign: "middle" });
    txt(s, [{ text: q, options: { bold: true, fontSize: 17, breakLine: true, paraSpaceAfter: 4 } }, { text: d, options: { fontSize: 15, color: C.accent3 } }],
      { x: 4.7, y, w: 7.8, h: 1.45, valign: "middle" });
  });
  s.addNotes("");
});

add("appendix", "TITLE", (s) => {
  pill(s, "발표에서는 다루지 않습니다", 0.8, 1.3, 2.9, { fill: C.accent1, color: C.background1, h: 0.36, fontSize: 13 });
  s.addText("부록", { placeholder: "title" });
  s.addText("시연으로 DQN 수리 · 방법별 종합표 · 관련 연구 · 기법 선택 근거 · 참고문헌", { placeholder: "body" });
  s.addNotes("");
});

add("api", "CONTENT", (s, m) => {
  header(s, m);
  s.addText("전제 재검증: 해석기를 상용 모델로 바꾸면", { placeholder: "title" });
  chartCard(s, 0.6, 1.7, 5.0, 3.95, "api-chart-card");
  s.addChart(pres.ChartType.bar, [{ name: "확신한 오답", labels: ["규칙", "로컬 1.7B", "로컬 8B", "GPT-5.6 Luna"], values: [0.415, 0.466, 0.513, 0.03] }], {
    x: 0.75, y: 1.85, w: 4.7, h: 3.65, ...AX, barDir: "col", barGapWidthPct: 55, chartColors: [SLATE400, SLATE400, SLATE400, H.accent1],
    showValue: true, dataLabelFormatCode: "0%", dataLabelPosition: "outEnd", showLegend: false,
    valAxisMinVal: 0, valAxisMaxVal: 0.7, valAxisLabelFormatCode: "0%", valAxisMajorUnit: 0.1,
    showTitle: true, title: "값이 없는 답을 틀린 값으로 확신한 비율", objectName: "api-chart" });
  const c = (t, o = {}) => cell(t, { fontSize: 13, ...o });
  const hi = { bold: true, color: C.accent1 };
  const rows = [
    [HEAD("정책"), HEAD("찾아낸 지원"), HEAD("추천 정확도"), HEAD("보상")],
    [c("Luna로 읽고, 못 읽으면 다시 묻기", { ...hi, align: "left" }), c("94%", hi), c("90%", hi), c("+0.12 ~ +0.24", hi)],
    [c("Actor-Critic (로컬 해석기)", { align: "left" }), c("92%"), c("82%"), c("−0.08")],
    [c("규칙만 + 다시 묻기", { align: "left" }), c("83%"), c("88%"), c("−0.19")],
    [c("Luna로 읽기만 (다시 묻지 않음)", { align: "left" }), c("73%"), c("79%"), c("−0.80 ~ −0.54")],
  ];
  s.addTable(rows, { x: 5.9, y: 1.7, w: 6.83, colW: [3.2, 1.15, 1.15, 1.33], rowH: 0.5, border: BORDER, margin: [0.03, 0.1, 0.03, 0.1], objectName: "api-table" });
  card(s, 5.9, 4.4, 6.83, 1.25, "white", "api-note");
  txt(s, [
    { text: "더 단순한 구성이 더 높았습니다. ", options: { bold: true, color: C.accent1 } },
    { text: "새 학습 없이, 정해진 순서(규칙 → Luna → 다시 묻기)만으로 지원을 더 찾고 잘못 추천은 절반으로 줄었습니다. 다만 다시 묻기를 빼면 73%로 떨어집니다." },
  ], { x: 6.12, y: 4.45, w: 6.4, h: 1.15, fontSize: 13, color: C.text1, valign: "middle" });
  card(s, 0.6, 5.85, 12.13, 0.8, "dark", "api-sum");
  txt(s, "핵심은 정확도보다 ‘모른다’고 말하는 능력 — 그래야 다시 묻기가 제때 작동합니다", { x: 0.9, y: 5.85, w: 7.6, h: 0.8, fontSize: 15, bold: true, color: C.background1, valign: "middle" });
  txt(s, "사후 확인 · val 2,000가구 · 2,284문장, 약 0.18달러", { x: 8.5, y: 5.85, w: 4.0, h: 0.8, fontSize: 12, color: SLATE400, valign: "middle", align: "right" });
  s.addNotes("마지막으로 이 연구의 전제를 다시 확인했습니다. 해석기를 상용 모델인 GPT-5.6 Luna로 바꿔 같은 답변 2,284문장을 읽혔습니다. 왼쪽 그래프는 값이 없는 답을 틀린 값으로 확신한 비율입니다. 로컬 모델은 절반 가까이였고 Luna는 3퍼센트였습니다. 모르는 것을 모른다고 말하는 것입니다. 그 결과가 오른쪽 표입니다. 규칙으로 읽고, 못 읽으면 Luna로 읽고, 그래도 못 읽으면 다시 묻는 단순한 순서만으로 지원의 94퍼센트를 찾았고 추천 정확도는 90퍼센트였습니다. 로컬 해석기 위에서 학습한 Actor-Critic보다 높습니다. 반대로 Luna로 읽기만 하고 다시 묻지 않으면 73퍼센트로 떨어집니다. 좋은 해석기를 써도 다시 묻기는 필요했습니다. 이 확인은 결과를 모두 본 뒤에 한 것이고, 이 환경에서 강화학습을 새로 학습하지는 않았습니다.");
});

// ── 조립: 순서·파트·상단 표시는 여기서 정한다 ─────────────────────────────
const ORDER_FULL = [
  [0, "title"], [0, "toc"],
  [1, "bg", "배경"], [1, "overview", "개요와 목적"], [1, "decisions", "순차 결정 문제"],
  [2, "ref1", "관련 연구 ①"], [2, "ref2", "관련 연구 ②"], [2, "approach", "접근 방법"],
  [3, "mdp", "상태 · 행동 · 보상"], [3, "mdp_action", "행동 설계"], [3, "mdp_reward", "보상 설계"],
  [4, "data", "활용한 데이터"], [4, "pipeline", "전체 파이프라인"], [4, "harness", "하네스"],
  [4, "s1rules", "① 서비스 규칙"], [4, "s2hh", "② 가구"], [4, "s3ans", "③ 답변"], [4, "s4parser", "④ 해석기"],
  [5, "ladder", "구현 검증"], [5, "why", "기법 선택 근거"], [5, "hyper", "DQN 학습"], [5, "r_behavior", "학습된 행동"], [5, "sweep", "보상에 대한 반응"],
  [6, "evalproc", "평가 절차"], [6, "r_base", "사전 baseline 비교"], [6, "r_simple", "더 단순한 정책과 비교"],
  [6, "r_cost", "재확인 비용 실험"], [6, "r_flip", "답변 틀의 변동"], [6, "r_diag", "원인 진단"],
  [7, "fix_dqn", "DQN 수리"], [7, "ac", "Actor-Critic"], [7, "curves", "학습 곡선"], [7, "episode", "에피소드 예시"], [7, "rank", "종합"],
  [7, "api", "전제 재검증"], [8, "concl", "결론"], [8, "lessons", "배운 것과 다음 단계"], [8, "refs", "참고문헌"],
];
// 10분 버전: 본문 14장(대본은 SHORT_NOTES, 약 8분) + 부록(대본 없음)
const ORDER_SHORT = [
  [0, "title"], [0, "toc_short"],
  [1, "overview", "개요와 목적"], [1, "decisions", "풀어야 할 문제"],
  [2, "mdp", "MDP 설계"], [2, "pipeline", "환경 구축"], [2, "ladder", "알고리즘 검증과 학습"],
  [3, "r_base", "test 결과"], [3, "r_simple", "약점 진단"],
  [3, "ac", "개선: Actor-Critic"], [3, "episode", "실제 동작"], [3, "api", "전제 재검증"],
  [3, "concl", "결론"], [3, "lessons", "배운 것과 다음 단계"],
  [0, "appendix"],
  // 부록은 6장 (시연으로 DQN 수리, 방법별 종합표, 관련 연구 2장, 기법 선택 근거, 참고문헌).
  ...["fix_dqn", "rank", "ref1", "ref2", "why", "refs"].map((k) => [4, k, ""]),
];
const SHORT_NOTES = {
  title: "안녕하세요. 복지서비스 자격 탐색 에이전트 프로젝트를 발표하겠습니다. 시민에게 질문하고, 답을 해석하고, 필요하면 다시 확인한 뒤, 받을 수 있는 복지서비스를 추천하는 에이전트입니다. 결론부터 말씀드리면, 대화만으로 받을 수 있는 지원 열 개 중 아홉 개 이상을 찾았고, 강화학습이 필요한 조건과 필요 없는 조건을 확인했습니다.",
  toc_short: "목적, 방법론, 결과 순서로 말씀드리겠습니다.",
  overview: "먼저 목적입니다. 우리나라 복지는 본인이 신청해야 받는 구조인데, 조건이 복잡해서 몰라서 못 받는 경우가 생깁니다. 그래서 왼쪽 그림처럼 에이전트가 질문과 해석, 재확인을 거쳐 자격 서비스를 추천하도록 했습니다. 목적은 오른쪽의 세 가지입니다. 실제 공공 규칙으로 시뮬레이터를 만들고, 강화학습으로 결정을 학습하고, 그것이 정말 필요한지 검증하는 것입니다.",
  decisions: "중앙부처 복지서비스만 461개이고, 시민의 답은 '한 200 좀 넘어요'처럼 자유로운 말입니다. 그래서 에이전트는 오른쪽의 네 가지를 결정해야 합니다. 무엇을 물을지, 어떤 해석기로 읽을지, 다시 물을지, 언제 멈추고 추천할지입니다. 앞의 결정이 뒤의 선택지를 바꾸고 보상은 대화가 끝나야 나오기 때문에 강화학습으로 다뤘습니다. 이 연구의 전제는, 해석 수단마다 비용과 정확도가 다르다는 것입니다.",
  mdp: "여기서부터 방법론입니다. 먼저 이 문제를 MDP로 정의했습니다. 왼쪽이 상태입니다. 답변과 해석 결과, 서비스별 판정을 담은 589차원 관측이고, 실제 값은 보이지 않는 부분 관측 문제입니다. 가운데가 행동입니다. 처음에는 98개였는데 학습에 실패해서, 다음 질문, 1.7B 모델이나 8B 모델로 다시 읽기, 다시 묻기, 추천과 이관의 매크로 여섯 개로 줄였습니다. 오른쪽이 보상입니다. 추천이 얼마나 맞았는지로 주고, 놓친 지원에는 두 배의 벌점을, 질문과 해석에는 비용을 줍니다.",
  pipeline: "학습 환경은 이 파이프라인으로 만들었습니다. 윗줄은 서비스로, 공공 API의 461개 중 34개를 규칙으로 옮겼습니다. 가운뎃줄은 가구로, 합성 페르소나 11만 가구를 공식 통계로 보정했습니다. 아랫줄은 답변으로, 로컬 LLM이 말투만 쓰고 숫자는 코드가 채워 정답을 보장했습니다. 해석기는 로컬 모델 두 개로, 답을 만든 모델과 계열을 달리했습니다. 붉은 표시가 가드레일이고, test는 한 번만 평가하고 잠갔습니다.",
  ladder: "학습 전에 구현부터 검증했습니다. 정답을 아는 축소판에서, 그래프의 검은 선이 동적 계획법으로 구한 최적값입니다. 정책 반복과 가치 반복은 이 값에 정확히 일치했고, Sarsa와 Q-learning 같은 표본 기반 방법도 3.4퍼센트 이내로 수렴했습니다. 본 환경은 관측이 589차원이라 DQN을 썼습니다.",
  r_base: "이제 결과입니다. test 1만 가구에서, 그래프의 붉은 막대가 매크로 DQN이고 마이너스 0.28입니다. 사전에 지정한 규칙들보다 높았고, 답변 틀 19개 전부에서 높았습니다. 다만 비용을 줄인다는 사전 가설은 미달이었습니다.",
  r_simple: "다음으로 DQN의 약점을 찾으려고 더 강한 비교 대상을 세웠습니다. 위의 세 숫자를 보시면, 못 읽으면 다시 묻는 단순한 규칙이 마이너스 0.19, DQN과 똑같은 행동만 쓰도록 손으로 쓴 정책이 마이너스 0.24로, 둘 다 DQN의 마이너스 0.44보다 높았습니다. 행동 공간은 충분한데 DQN이 그 정책을 찾지 못한 학습 문제라고 진단했고, 실제로 그 정책의 시연을 주자 DQN은 마이너스 0.22까지 회복했습니다.",
  ac: "그래서 학습 방법을 바꿨습니다. 정책을 직접 학습하는 Actor-Critic은 평균 보상이 마이너스 0.09로, DQN은 물론 튜닝한 규칙보다도 높았습니다. 표를 보시면 놓친 지원이 가구당 0.60개에서 0.29개로 줄었습니다. 놓친 지원에 두 배 벌점을 준 보상 설계와 맞는 방향입니다. 다만 seed에 따른 편차가 커서 확증이 더 필요합니다.",
  episode: "학습된 정책이 실제로 움직이는 모습입니다. 67세 1인 가구입니다. 7번 턴에서 배우자를 묻자 '각자의 삶을 살아가고 있어요'라는 답이 와서 판단 불가가 나왔습니다. 정책은 두 번 다시 묻고, 그래도 안 되자 가장 싼 1.7B 모델로 다시 읽은 뒤 추천해서 자격 서비스 열한 개를 모두 맞췄습니다. 이때 1.7B 모델은 답을 잘못 읽었습니다. 로컬 LLM의 오독이 실제로 일어납니다.",
  api: "마지막으로 전제를 다시 확인했습니다. 해석기를 상용 모델인 GPT-5.6 Luna로 바꿔 같은 답변을 읽혔습니다. 값이 없는 답을 틀린 값으로 확신한 비율이, 로컬 모델은 절반 가까이였고 Luna는 3퍼센트였습니다. 모르는 것을 모른다고 말합니다. 그래서 표의 첫 줄처럼, 못 읽으면 Luna로 읽고 그래도 안 되면 다시 묻는 단순한 순서만으로 지원의 94퍼센트를 찾았습니다. Actor-Critic보다 높습니다. 다시 묻지 않으면 73퍼센트로 떨어집니다. 결과를 본 뒤에 한 사후 확인입니다.",
  concl: "결론입니다. 찾아낸 지원의 비율이, 처음의 DQN은 72퍼센트, 규칙만 쓰면 83퍼센트, Actor-Critic은 92퍼센트, 상용 해석기에 다시 묻기를 붙이면 94퍼센트였습니다. 강화학습은 해석기가 부정확할 때 그 빈틈을 메웠고, 해석기가 좋아지자 단순한 규칙으로 충분했습니다. 쓰임새는 신청 전 안내입니다. 받을 가능성이 있는 지원을 대화로 좁혀 주고, 최종 판정은 담당자가 합니다. 아직은 합성 데이터에서만 확인했습니다.",
  lessons: "배운 것은 세 가지입니다. 첫째, 전제를 가장 먼저 검증해야 합니다. 해석기를 고르는 문제를 풀었지만, 더 좋은 해석기를 쓰자 문제 자체가 달라졌습니다. 둘째, 해석기는 모른다고 말할 줄 알아야 합니다. 셋째, 강한 비교 대상을 세워야 약점이 보입니다. 다음 단계는, 상용 해석기 환경에서 강화학습을 다시 학습해 단순한 규칙을 넘는지 확인하고, 사람이 직접 쓴 답변으로 검증하고, 개인정보 제약 아래에서 쓸 수 있는 모델로 넓히는 것입니다. 감사합니다.",
};
const ORDER = SHORT ? ORDER_SHORT : ORDER_FULL;
const byKey = Object.fromEntries(slides.map((sl) => [sl.key, sl]));
let current = null;
ORDER.forEach(([part, key, label], i) => {
  const sl = byKey[key];
  if (!sl) throw new Error(`슬라이드 없음: ${key}`);
  if (ONLY && ONLY !== i + 1) return;
  const isAppendix = SHORT && (key === "appendix" || part === PARTS.length);
  const section = isAppendix ? "부록" : part === 0 ? "시작" : `${part}. ${PARTS[part - 1]}`;
  if (!ONLY && section !== current) { pres.addSection({ title: section }); current = section; }
  const s = ONLY ? pres.addSlide({ masterName: sl.master }) : pres.addSlide({ masterName: sl.master, sectionTitle: section });
  if (SHORT) { // 10분 버전: 본문은 짧은 대본으로 바꾸고, 부록은 대본을 비운다
    const orig = s.addNotes.bind(s);
    s.addNotes = () => orig(isAppendix ? "부록 — 발표에서는 다루지 않습니다." : SHORT_NOTES[key] ?? "");
  }
  sl.build(s, { part, label });
});

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  const JSZip = require(require.resolve("jszip", { paths: [require.resolve("pptxgenjs")] }));
  const zip = await JSZip.loadAsync(fs.readFileSync(OUT));
  const out = new JSZip(); // 폴더 항목 없이 다시 묶는다
  for (const name of Object.keys(zip.files)) {
    const f = zip.files[name];
    if (f.dir) continue;
    if (/^ppt\/(slides|slideLayouts)\/[^/]+\.xml$/.test(name)) {
      // 한글이 단어 중간에서 끊기지 않게: 문단에 latinLnBrk="0", 언어는 ko-KR
      const xml = (await f.async("string")).replace(/<a:pPr(?![^>]*latinLnBrk)([ >/])/g, '<a:pPr latinLnBrk="0"$1')
        .replace(/lang="en-US"/g, 'lang="ko-KR"');
      out.file(name, xml, { createFolders: false });
    } else if (/^ppt\/theme\/theme\d+\.xml$/.test(name)) {
      // 한글은 테마의 동아시아 글꼴을 따른다
      // 한국어(ko-KR)는 테마의 script="Hang" 글꼴(기본 맑은 고딕)을 쓰므로 그것도 바꾼다
      const xml = (await f.async("string")).replace(/<a:ea typeface="[^"]*"/g, `<a:ea typeface="${THEME.bodyFontFace}"`)
        .replace(/<a:font script="Hang" typeface="[^"]*"/g, `<a:font script="Hang" typeface="${THEME.bodyFontFace}"`);
      out.file(name, xml, { createFolders: false });
    } else {
      out.file(name, await f.async("nodebuffer"), { createFolders: false });
    }
  }
  fs.writeFileSync(OUT, await out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("written", OUT, ONLY ? `(slide ${ONLY})` : `(${ORDER.length} slides)`);
})();
