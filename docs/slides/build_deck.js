// 발표 자료 생성: node build_deck.js <out.pptx> [슬라이드 번호(1부터) — QA용 단일 슬라이드]
const pptxgen = require("pptxgenjs");
const path = require("path");
const fs = require("fs");
const SK = process.env.PPTX_SKILL_DIR;
const { applyTheme } = require(path.join(SK, "scripts/apply_theme.js"));

const OUT = process.argv[2];
const ONLY = process.argv[3] ? Number(process.argv[3]) : null;

const THEME = {
  name: "Welfare RL",
  headFontFace: "Apple SD Gothic Neo",
  bodyFontFace: "Apple SD Gothic Neo",
  colors: {
    dk1: "172A30", lt1: "FFFFFF", dk2: "0F4C5C", lt2: "EEF4F3",
    accent1: "0F7C82", accent2: "E36414", accent3: "5F6C72", accent4: "9BC1BC",
    accent5: "F2A65A", accent6: "2E4057", hlink: "0F7C82", folHlink: "5F6C72",
  },
};
const H = THEME.colors; // 차트처럼 hex만 받는 곳에 쓴다

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.33 x 7.5
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "복지서비스 자격 탐색 에이전트";
const C = pres.SchemeColor;
const DECK = "복지서비스 자격 탐색 에이전트";

pres.defineSlideMaster({
  title: "TITLE", background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.8, y: 1.9, w: 11.7, h: 1.3, fontSize: 44, bold: true, color: C.background1, align: "left", valign: "bottom", margin: 0 }, text: "" } },
    { placeholder: { options: { name: "body", type: "body", x: 0.8, y: 3.4, w: 11.7, h: 0.8, fontSize: 22, color: C.background2, align: "left", valign: "top", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({
  title: "CONTENT", background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.4, w: 12.13, h: 0.95, fontSize: 32, bold: true, color: C.text1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: DECK, options: { x: 0.6, y: 6.98, w: 6, h: 0.3, fontSize: 10, color: C.accent3, margin: 0 } } },
  ],
  slideNumber: { x: 12.13, y: 6.98, w: 0.6, h: 0.3, fontSize: 10, color: C.accent3, align: "right" },
});
pres.defineSlideMaster({
  title: "STATEMENT", background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.4, w: 12.13, h: 0.95, fontSize: 32, bold: true, color: C.background1, align: "left", valign: "middle", margin: 0 }, text: "" } },
    { text: { text: DECK, options: { x: 0.6, y: 6.98, w: 6, h: 0.3, fontSize: 10, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: 12.13, y: 6.98, w: 0.6, h: 0.3, fontSize: 10, color: C.accent4, align: "right" },
});

// ── 도우미 ─────────────────────────────────────────────────────────
const txt = (s, t, o) => s.addText(t, { isTextBox: true, margin: 0, color: C.text1, fontSize: 14, valign: "top", align: "left", ...o });
const card = (s, x, y, w, h, fill, name) =>
  s.addShape(pres.ShapeType.roundRect, { x, y, w, h, rectRadius: 0.08, fill: { color: fill || C.background2 }, line: { color: fill || C.background2, width: 0 }, objectName: name || "card" });
const badge = (s, n, x, y, color) => {
  s.addShape(pres.ShapeType.ellipse, { x, y, w: 0.44, h: 0.44, fill: { color: color || C.accent1 }, line: { color: color || C.accent1, width: 0 }, objectName: `badge-${n}` });
  txt(s, String(n), { x, y, w: 0.44, h: 0.44, align: "center", valign: "middle", fontSize: 14, bold: true, color: C.background1 });
};
const bullets = (items, o = {}) => items.map((t, i) => ({ text: t, options: { bullet: true, breakLine: i < items.length - 1, paraSpaceAfter: 6, ...o } }));
const AX = { catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", dataLabelFontFace: "+mn-lt", legendFontFace: "+mn-lt", titleFontFace: "+mn-lt",
  catAxisLabelFontSize: 12, valAxisLabelFontSize: 12, dataLabelFontSize: 12, legendFontSize: 12, titleFontSize: 14,
  catAxisLabelColor: H.accent3, valAxisLabelColor: H.accent3, dataLabelColor: H.dk1, legendColor: H.dk1, titleColor: H.dk1,
  valGridLine: { color: "DDE5E4", size: 0.5 }, catGridLine: { style: "none" } };
const HEAD = (t, w) => ({ text: t, options: { bold: true, color: C.background1, fill: { color: C.text2 }, fontSize: 14, align: "center", valign: "middle" } });
const cell = (t, o = {}) => ({ text: t, options: { fontSize: 14, color: C.text1, align: "center", valign: "middle", ...o } });
const BORDER = { type: "solid", color: "DDE5E4", pt: 0.75 };

const slides = [];
const add = (section, master, build) => slides.push({ section, master, build });

// 1 ── 제목
add("문제와 방법", "TITLE", (s) => {
  s.addText(DECK, { placeholder: "title" });
  s.addText("질문·해석 라우팅에 강화학습을 적용하고, 정말 필요한지 검증하기", { placeholder: "body" });
  const steps = ["질문", "해석", "재확인", "추천"];
  steps.forEach((t, i) => {
    const x = 0.8 + i * 2.05;
    card(s, x, 4.75, 1.75, 0.62, C.accent1, `step-${i}`);
    txt(s, t, { x, y: 4.75, w: 1.75, h: 0.62, align: "center", valign: "middle", fontSize: 18, bold: true, color: C.background1 });
    if (i < steps.length - 1) txt(s, "›", { x: x + 1.75, y: 4.75, w: 0.3, h: 0.62, align: "center", valign: "middle", fontSize: 22, color: C.accent4 });
  });
  txt(s, "심층강화학습 프로젝트 · 학번 / 성명", { x: 0.8, y: 6.3, w: 11.7, h: 0.4, fontSize: 16, color: C.accent4 });
  s.addNotes("안녕하세요. 복지서비스 자격 탐색 에이전트 프로젝트를 발표하겠습니다. 시민에게 질문을 하고, 자유롭게 말한 답변을 해석해서, 받을 수 있는 복지서비스를 추천하는 에이전트입니다. 이 과정의 결정을 강화학습으로 학습시켰고, 그 다음에는 강화학습이 정말 필요했는지를 엄격하게 검증했습니다. 결론부터 말씀드리면, 단순한 규칙보다 낫다는 증거는 얻지 못했습니다. 오늘은 그 결론에 이른 과정을 보여드리겠습니다.");
});

// 2 ── 문제
add("문제와 방법", "CONTENT", (s) => {
  s.addText("에이전트가 내려야 하는 네 가지 결정", { placeholder: "title" });
  txt(s, [
    { text: "중앙부처 복지서비스만 461개입니다. 서비스마다 나이, 가구, 소득, 주거 조건이 달라 시민이 받을 수 있는 지원을 스스로 찾기 어렵습니다.", options: { breakLine: true, paraSpaceAfter: 10 } },
    { text: "상담 에이전트는 질문으로 조건을 알아내야 하고, 시민의 답은 자유 서술이라 해석이 필요합니다." },
  ], { x: 0.6, y: 1.6, w: 4.5, h: 2.3, fontSize: 16 });
  card(s, 0.6, 4.0, 4.5, 1.2, C.background2, "quote");
  txt(s, [
    { text: "“한 200 좀 넘어요”", options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } },
    { text: "규칙으로 읽을까, LLM에 맡길까, 다시 물을까?", options: { fontSize: 14 } },
  ], { x: 0.85, y: 4.15, w: 4.0, h: 0.95 });
  const items = [
    ["무엇을 물을까", "남은 후보 서비스를 가장 많이 가르는 조건부터"],
    ["어떤 해석기로 읽을까", "규칙(무료) · 소형 LLM · 중형 LLM"],
    ["다시 물을까", "답이 애매하면 같은 것을 다시 질문"],
    ["언제 멈추고 추천할까", "질문과 해석에는 비용이 든다"],
  ];
  items.forEach(([h, d], i) => {
    const x = 5.5 + (i % 2) * 3.72, y = 1.6 + Math.floor(i / 2) * 1.85;
    card(s, x, y, 3.5, 1.6, C.background2, `decision-${i + 1}`);
    badge(s, i + 1, x + 0.25, y + 0.25);
    txt(s, h, { x: x + 0.85, y: y + 0.25, w: 2.5, h: 0.44, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d, { x: x + 0.25, y: y + 0.85, w: 3.0, h: 0.65, fontSize: 14 });
  });
  card(s, 0.6, 5.55, 12.13, 1.05, C.text2, "question");
  txt(s, "연구 질문 — 이 결정들에 강화학습이 정말 필요한가? 단순한 규칙보다 나은가?", { x: 0.9, y: 5.55, w: 11.5, h: 1.05, fontSize: 20, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("먼저 문제입니다. 중앙부처 복지서비스만 461개이고 조건이 제각각이라, 시민이 스스로 찾기 어렵습니다. 상담 에이전트는 네 가지를 결정해야 합니다. 무엇을 물을지, 답변을 어떤 해석기로 읽을지, 다시 물을지, 그리고 언제 멈추고 추천할지입니다. 예를 들어 소득을 물었는데 '한 200 좀 넘어요'라는 답이 오면, 규칙으로 읽을지, 비용을 내고 LLM에 맡길지, 아예 다시 물을지를 정해야 합니다. 이 프로젝트의 질문은, 이 결정들에 강화학습이 정말 필요한가입니다.");
});

// 3 ── 데이터와 시뮬레이터
add("문제와 방법", "CONTENT", (s) => {
  s.addText("데이터와 시뮬레이터", { placeholder: "title" });
  const cards = [
    ["서비스 규칙", "34개", "공식 선정기준을 규칙으로 옮김. 조건마다 원문을 인용"],
    ["가구", "11만", "합성 페르소나에 소득·주거를 공식 통계로 보정"],
    ["답변", "3,888문장", "LLM이 말투를 쓰고 숫자는 코드가 채워 정답을 보장"],
    ["해석기", "3종", "규칙 · 소형 LLM · 중형 LLM. 출력을 캐싱해 학습 중 LLM 호출 없음"],
  ];
  cards.forEach(([h, big, d], i) => {
    const x = 0.6 + i * 3.11;
    card(s, x, 1.6, 2.8, 2.45, C.background2, `data-${i + 1}`);
    badge(s, i + 1, x + 0.22, 1.8);
    txt(s, h, { x: x + 0.8, y: 1.8, w: 1.9, h: 0.44, fontSize: 16, bold: true, valign: "middle" });
    txt(s, big, { x: x + 0.22, y: 2.38, w: 2.4, h: 0.6, fontSize: 28, bold: true, color: C.accent1, valign: "middle" });
    txt(s, d, { x: x + 0.22, y: 3.02, w: 2.4, h: 0.95, fontSize: 14 });
    if (i < cards.length - 1) txt(s, "›", { x: x + 2.8, y: 2.5, w: 0.31, h: 0.6, align: "center", valign: "middle", fontSize: 24, color: C.accent1 });
  });
  txt(s, "답변의 네 가지 유형 (에이전트에게는 보이지 않는다)", { x: 0.6, y: 4.3, w: 12.13, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
  const rows = [
    [HEAD("유형"), HEAD("예시"), HEAD("맞는 대응")],
    [cell("분명함", { bold: true }), cell("“월 230만 원이요”"), cell("규칙 해석기로 충분")],
    [cell("해석 어려움", { bold: true }), cell("“마흔다섯 살” · “연봉으로 치면 2,760만 원”"), cell("더 좋은 해석기로 다시 읽기")],
    [cell("애매함", { bold: true }), cell("“200에서 300만 원 사이”"), cell("다시 묻기")],
    [cell("회피·엉뚱함", { bold: true }), cell("“제 월급만 120만 원이에요”"), cell("다시 묻기")],
  ];
  s.addTable(rows, { x: 0.6, y: 4.78, w: 12.13, colW: [2.4, 5.9, 3.83], rowH: 0.4, border: BORDER, objectName: "answer-types" });
  s.addNotes("환경은 네 가지 재료로 만들었습니다. 첫째, 복지서비스 461개 중 판정 가능한 34개의 선정기준을 규칙으로 옮겼고, 조건마다 공식 원문을 인용했습니다. 둘째, 합성 페르소나 11만 가구에 소득과 주거 정보를 공식 통계에 맞춰 보강했습니다. 셋째, 시민의 답변은 LLM이 말투를 쓰고 숫자는 코드가 채워서 정답이 보장되게 했습니다. 넷째, 답변을 읽는 해석기 세 종류의 출력을 미리 캐싱해서, 학습 중에는 LLM을 부르지 않습니다. 답변에는 네 가지 유형이 있는데, 이 유형은 에이전트에게 보이지 않습니다.");
});

// 4 ── MDP
add("문제와 방법", "CONTENT", (s) => {
  s.addText("MDP 정의: 상태 · 행동 · 보상", { placeholder: "title" });
  const cols = [
    ["상태 (관측)", ["속성별 답변 이력과 해석기별 값·신뢰도", "해석기끼리 결과가 어긋나는지", "서비스별 판정: 참 · 거짓 · 모름", "지금 추천하면 기대 점수"]],
    ["행동 (매크로 6개)", ["다음 질문 (순서는 greedy가 정함)", "소형 LLM으로 다시 읽기", "중형 LLM으로 다시 읽기", "같은 것을 다시 묻기", "추천하고 종료 / 상담원 이관"]],
    ["보상", ["종료 시: (맞춘 서비스 − 잘못 추천 − 2 × 놓친 서비스) ÷ 자격 서비스 수", "질문 −0.02, 다시 묻기 −0.04", "소형 LLM −0.01, 중형 LLM −0.05"]],
  ];
  cols.forEach(([h, items], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 1.6, 3.85, 3.85, C.background2, `mdp-${i + 1}`);
    txt(s, h, { x: x + 0.28, y: 1.78, w: 3.3, h: 0.5, fontSize: 20, bold: true, color: C.accent1, valign: "middle" });
    txt(s, bullets(items, { paraSpaceAfter: 10 }), { x: x + 0.28, y: 2.45, w: 3.3, h: 2.9, fontSize: 16 });
  });
  card(s, 0.6, 5.7, 12.13, 0.95, C.text2, "pomdp");
  txt(s, "부분 관측 — 실제 값은 보이지 않고, 해석기의 오답과 ‘판단 불가’가 그대로 섞여 들어옵니다", { x: 0.9, y: 5.7, w: 11.5, h: 0.95, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("이 문제를 MDP로 정의했습니다. 상태에는 속성별 답변 이력과 해석기별 값과 신뢰도, 서비스별 판정, 그리고 지금 추천하면 얻을 기대 점수가 들어갑니다. 행동은 매크로 행동 여섯 개입니다. 다음 질문, 소형 또는 중형 LLM으로 다시 읽기, 다시 묻기, 추천, 이관입니다. 질문 순서 자체는 greedy 규칙이 정하고, 강화학습은 해석기 선택과 재확인, 멈춤을 배웁니다. 보상은 끝날 때 추천이 얼마나 맞았는지로 주고, 놓친 지원에는 두 배의 벌점을 줍니다. 질문과 해석에는 비용이 듭니다. 실제 값은 관측되지 않기 때문에 부분 관측 문제입니다.");
});

// 5 ── 학습과 검증 절차
add("문제와 방법", "CONTENT", (s) => {
  s.addText("DP로 검증하고, 평가 규칙은 먼저 고정", { placeholder: "title" });
  s.addChart(pres.ChartType.line, [
    { name: "Q-learning", labels: ["2천", "1만", "5만", "20만"], values: [0.357, 0.450, 0.458, 0.466] },
    { name: "DP 최적값", labels: ["2천", "1만", "5만", "20만"], values: [0.476, 0.476, 0.476, 0.476] },
  ], { x: 0.6, y: 1.55, w: 6.4, h: 5.1, ...AX, chartColors: [H.accent1, H.accent3], lineSize: 3, lineDataSymbolSize: 8,
    showTitle: true, title: "축소판: 학습 에피소드 수에 따른 정책 가치", showLegend: true, legendPos: "b",
    valAxisMinVal: 0.3, valAxisMaxVal: 0.5, valAxisLabelFormatCode: "0.00", showValue: false, objectName: "s1-chart" });
  const items = [
    ["축소판에서 DP와 대조", "속성 4개, 서비스 6개. Q-learning이 DP 최적값의 2.2% 이내로 수렴"],
    ["본 환경은 DQN", "Double + Dueling, 행동 마스킹, n-step. 5개 seed"],
    ["평가 규칙을 먼저 고정", "가설과 판정 기준을 실행 전에 커밋. test는 한 번만 평가하고 잠금"],
  ];
  items.forEach(([h, d], i) => {
    const y = 1.6 + i * 1.72;
    card(s, 7.3, y, 5.43, 1.52, C.background2, `method-${i + 1}`);
    badge(s, i + 1, 7.55, y + 0.25);
    txt(s, h, { x: 8.15, y: y + 0.25, w: 4.4, h: 0.44, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d, { x: 7.55, y: y + 0.82, w: 4.95, h: 0.62, fontSize: 14 });
  });
  s.addNotes("학습은 세 단계로 진행했습니다. 먼저 속성 네 개, 서비스 여섯 개짜리 축소판을 만들어 동적 계획법으로 최적값을 구했습니다. 같은 환경에서 Q-learning을 돌리면 20만 에피소드에서 최적값의 2.2퍼센트 이내로 수렴합니다. 구현이 맞다는 확인입니다. 본 환경에서는 Double DQN과 Dueling 구조, 행동 마스킹, n-step 리턴을 썼습니다. 그리고 평가 규칙을 먼저 고정했습니다. 가설과 판정 기준을 실험 전에 커밋했고, test는 한 번만 평가하고 잠갔습니다.");
});

// 6 ── 결과 1
add("결과", "CONTENT", (s) => {
  s.addText("사전에 지정한 baseline보다는 높았다", { placeholder: "title" });
  const names = ["오라클 (상한)", "매크로 DQN", "임계값 cascade", "VoI 휴리스틱", "greedy", "모두 질문", "중형 LLM 고정", "평면 DQN (98행동)"];
  const vals = [0.561, -0.279, -0.569, -0.572, -0.821, -0.898, -0.945, -1.101];
  s.addChart(pres.ChartType.bar, [{ name: "test 평균 보상", labels: names, values: vals }], {
    x: 0.6, y: 1.55, w: 7.3, h: 5.1, ...AX, barDir: "bar", barGapWidthPct: 45,
    chartColors: [H.accent3, H.accent1, H.accent2, H.accent2, H.accent2, H.accent2, H.accent2, H.accent4],
    catAxisOrientation: "maxMin", catAxisLabelPos: "low", valAxisHidden: true, valGridLine: { style: "none" },
    showValue: true, dataLabelFormatCode: "+0.00;-0.00", showLegend: false,
    showTitle: true, title: "test 평균 보상 (1만 가구, DQN은 5 seed 평균)", objectName: "test-chart" });
  card(s, 8.2, 1.6, 4.53, 2.35, C.background2, "stat");
  txt(s, "19 / 19", { x: 8.45, y: 1.72, w: 4.0, h: 0.95, fontSize: 54, bold: true, color: C.accent1, valign: "middle" });
  txt(s, "test의 답변 틀 19개 모두에서 DQN이 사전 baseline 3종보다 높았습니다 (임계값 cascade 대비 +0.12 ~ +1.04)", { x: 8.45, y: 2.72, w: 4.05, h: 1.15, fontSize: 14 });
  card(s, 8.2, 4.2, 4.53, 2.45, C.background2, "h1");
  txt(s, "그러나 사전 가설 H1은 미달", { x: 8.45, y: 4.35, w: 4.05, h: 0.45, fontSize: 16, bold: true, color: C.accent2, valign: "middle" });
  txt(s, bullets(["가설: 같은 정확도에서 비용 절감", "실제: 해석 비용 0.070 대 0.060", "이득은 정밀도에서 (0.67 → 0.82)"]), { x: 8.45, y: 4.9, w: 4.05, h: 1.7, fontSize: 14 });
  s.addNotes("첫 번째 결과입니다. test 1만 가구에서 매크로 DQN의 평균 보상은 마이너스 0.28로, 사전에 지정한 규칙 baseline들보다 높았습니다. 답변 틀 단위로 쪼개 봐도 19개 틀 전부에서 높았습니다. 다만 두 가지를 말씀드려야 합니다. 첫째, 사전에 세운 가설은 같은 정확도에서 비용을 줄인다는 것이었는데, 실제로는 비용이 줄지 않아 가설은 미달입니다. 둘째, 처음 설계한 98개 행동의 평면 DQN은 학습에 실패했습니다. 그리고 이 결과만 보면 강화학습이 성공한 것처럼 보이지만, 다음 슬라이드부터 보실 내용 때문에 그렇게 결론 내릴 수 없습니다.");
});

// 7 ── DQN이 배운 것
add("결과", "CONTENT", (s) => {
  s.addText("DQN이 배운 것: 못 읽으면 다시 묻기", { placeholder: "title" });
  const labels = ["분명함", "해석 어려움", "애매함", "회피·엉뚱함"];
  s.addChart(pres.ChartType.bar, [
    { name: "매크로 DQN", labels, values: [0.13, 0.38, 0.43, 0.46] },
    { name: "임계값 cascade", labels, values: [0.0, 0.07, 0.18, 0.44] },
  ], { x: 0.6, y: 1.55, w: 7.6, h: 5.1, ...AX, barDir: "col", barGrouping: "clustered", barGapWidthPct: 60,
    chartColors: [H.accent1, H.accent2], showValue: true, dataLabelFormatCode: "0.00", dataLabelPosition: "outEnd",
    showLegend: true, legendPos: "b", valAxisMinVal: 0, valAxisMaxVal: 0.6, valAxisLabelFormatCode: "0.0",
    showTitle: true, title: "답변 유형별로 다시 물어본 비율 (val 2,000가구)", objectName: "behavior-chart" });
  card(s, 8.5, 1.6, 4.23, 2.6, C.background2, "learned");
  txt(s, "유형을 보지 않고 배운 행동", { x: 8.75, y: 1.75, w: 3.75, h: 0.45, fontSize: 16, bold: true, valign: "middle" });
  txt(s, "답변 유형은 정책에게 보이지 않습니다. 해석기끼리 어긋나는지, ‘판단 불가’가 나왔는지만 보고 문제 있는 답변을 약 3배 더 자주 다시 물었습니다.", { x: 8.75, y: 2.28, w: 3.75, h: 1.85, fontSize: 14 });
  card(s, 8.5, 4.45, 4.23, 2.2, C.background2, "but");
  txt(s, "방향은 맞았다. 충분했을까?", { x: 8.75, y: 4.6, w: 3.75, h: 0.45, fontSize: 16, bold: true, color: C.accent2, valign: "middle" });
  txt(s, "에피소드당 다시 묻기는 DQN 2.1회. 같은 일을 더 철저히 하는 단순한 규칙은 3.8회였습니다.", { x: 8.75, y: 5.13, w: 3.75, h: 1.45, fontSize: 14 });
  s.addNotes("DQN이 무엇을 배웠는지 봤습니다. 답변 유형은 정책에게 보이지 않습니다. 그런데도 분명한 답변은 13퍼센트만 다시 묻고, 해석이 어렵거나 애매한 답변은 40퍼센트 안팎으로 다시 물었습니다. 임계값 규칙은 해석이 어려운 답변을 거의 다시 묻지 않습니다. 즉 DQN은 못 읽으면 다시 묻는다는 방향을 스스로 찾았습니다. 문제는 이것이 충분했느냐입니다.");
});

// 8 ── 핵심
add("결과", "CONTENT", (s) => {
  s.addText("그러나 더 단순한 정책이 DQN을 이겼다", { placeholder: "title" });
  const stats = [
    ["−0.189", "튜닝한 규칙", "못 읽으면 다시 묻기. LLM은 쓰지 않음", C.accent2],
    ["−0.243", "손으로 쓴 매크로 정책", "DQN과 똑같은 행동만 사용", C.accent1],
    ["−0.443", "매크로 DQN", "5 seed 평균", C.accent3],
  ];
  stats.forEach(([n, h, d, col], i) => {
    const x = 0.6 + i * 4.14;
    card(s, x, 1.6, 3.85, 1.75, C.background2, `stat-${i + 1}`);
    txt(s, n, { x: x + 0.28, y: 1.68, w: 3.3, h: 0.85, fontSize: 40, bold: true, color: col, valign: "middle" });
    txt(s, h, { x: x + 0.28, y: 2.5, w: 3.3, h: 0.38, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d, { x: x + 0.28, y: 2.88, w: 3.3, h: 0.38, fontSize: 14, valign: "middle" });
  });
  const rows = [
    [HEAD("재확인 비용"), HEAD("평가 틀"), HEAD("규칙"), HEAD("손으로 쓴 매크로"), HEAD("DQN"), HEAD("차이 중 회복")],
    [cell("0.04"), cell("train"), cell("−0.252"), cell("−0.362"), cell("−0.548"), cell("63%", { bold: true })],
    [cell("0.04"), cell("val"), cell("−0.189"), cell("−0.243"), cell("−0.443"), cell("79%", { bold: true })],
    [cell("0.1"), cell("train"), cell("−0.517"), cell("−0.542"), cell("−0.699"), cell("86%", { bold: true })],
    [cell("0.1"), cell("val"), cell("−0.417"), cell("−0.423"), cell("−0.604"), cell("97%", { bold: true })],
  ];
  s.addTable(rows, { x: 0.6, y: 3.6, w: 8.3, colW: [1.35, 1.05, 1.2, 2.1, 1.1, 1.5], rowH: 0.44, border: BORDER, objectName: "express-table" });
  card(s, 9.15, 3.6, 3.58, 2.2, C.text2, "takeaway");
  txt(s, [
    { text: "행동 공간은 충분했습니다. DQN이 찾지 못했습니다.", options: { bold: true, fontSize: 16, color: C.background1, breakLine: true, paraSpaceAfter: 8 } },
    { text: "기본 비용에서는 다시 물을 대상을 속성 하나로 묶은 설계도 일부 기여 (val 0.05, train 0.11)", options: { fontSize: 14, color: C.background2 } },
  ], { x: 9.38, y: 3.72, w: 3.15, h: 1.98 });
  txt(s, "val 탐색 결과입니다 (보고용 2,000가구, 재확인 비용 0.04). 튜닝한 규칙은 test에서 평가하지 않았고, 틀 집합이 바뀌어도 유지되는지는 검증하지 못했습니다.", { x: 0.6, y: 6.05, w: 12.13, h: 0.6, fontSize: 12, color: C.accent3 });
  s.addNotes("이 슬라이드가 발표의 핵심입니다. 사전에 지정한 baseline이 약했던 것은 아닌지 확인하려고, 규칙을 train에서 격자 탐색으로 튜닝했습니다. 그렇게 고른 규칙은 아주 단순합니다. 규칙 해석기가 못 읽으면 다시 묻고, LLM은 쓰지 않습니다. 이 규칙이 val에서 마이너스 0.19로 DQN의 마이너스 0.44보다 높았습니다. 다음으로 이 규칙을 DQN의 행동 공간으로 표현할 수 있는지 확인했습니다. DQN과 똑같은 행동만 쓰는 정책을 손으로 썼더니 마이너스 0.24가 나왔습니다. 규칙과 DQN의 차이 중 63에서 97퍼센트를 회복합니다. 즉 행동 공간은 충분했는데 DQN이 그 정책을 찾지 못한 것입니다. 다만 기본 비용에서는 다시 물을 대상을 속성 하나로 묶은 행동 설계도 일부 기여했습니다. 이 비교는 val에서 한 탐색 결과입니다.");
});

// 9 ── 재확인 비용 실험
add("결과", "CONTENT", (s) => {
  s.addText("다시 묻기가 비싸져도 DQN이 앞서지 못했다", { placeholder: "title" });
  const labels = ["0.04", "0.1", "0.2", "0.4", "0.8"];
  s.addChart(pres.ChartType.line, [
    { name: "수준별로 튜닝한 규칙", labels, values: [-0.189, -0.417, -1.066, -0.458, -0.458] },
    { name: "매크로 DQN (5 seed)", labels, values: [-0.443, -0.604, -0.672, -0.809, -0.867] },
  ], { x: 0.6, y: 1.55, w: 7.6, h: 4.45, ...AX, chartColors: [H.accent2, H.accent1], lineSize: 3, lineDataSymbolSize: 8,
    showTitle: true, title: "재확인 비용에 따른 val 평균 보상", showLegend: true, legendPos: "b", catAxisLabelPos: "low",
    valAxisMinVal: -1.2, valAxisMaxVal: 0, valAxisLabelFormatCode: "0.0", showValue: false, objectName: "cost-chart" });
  txt(s, "수준마다 규칙 121개 설정을 train에서 다시 튜닝했습니다. DQN은 재튜닝 없이 5 seed, 20만 스텝의 마지막 체크포인트입니다. val 탐색 결과입니다.", { x: 0.6, y: 6.08, w: 7.6, h: 0.6, fontSize: 12, color: C.accent3 });
  const rows = [
    [HEAD("재확인 비용"), HEAD("판정")],
    [cell("0.04"), cell("규칙 우세")],
    [cell("0.1"), cell("우열 불명")],
    [cell("0.2"), cell("DQN 우세", { bold: true, color: C.accent1 })],
    [cell("0.4"), cell("규칙 우세")],
    [cell("0.8 (스트레스)"), cell("규칙 우세")],
  ];
  s.addTable(rows, { x: 8.5, y: 1.6, w: 4.23, colW: [2.0, 2.23], rowH: 0.42, border: BORDER, objectName: "verdict-table" });
  card(s, 8.5, 4.35, 4.23, 2.3, C.background2, "overall");
  txt(s, "전체 판정 (실행 전에 정한 규칙)", { x: 8.75, y: 4.48, w: 3.75, h: 0.42, fontSize: 14, bold: true, color: C.accent3, valign: "middle" });
  txt(s, "0.2에서만 DQN이 높았습니다. 이웃 수준에서는 반대였으므로 고립된 한 점, 탐색적 신호로만 읽습니다.", { x: 8.75, y: 4.95, w: 3.75, h: 1.6, fontSize: 16, bold: true });
  s.addNotes("앞의 결과에서 다시 묻기가 너무 싸다는 문제가 보였습니다. 기본 설정에서 다시 묻는 비용이 중형 LLM보다 쌉니다. 그래서 다시 묻는 비용을 다섯 단계로 올려 가며 실험했습니다. 수준마다 규칙을 다시 튜닝했고, DQN도 다시 학습했습니다. 예측과 판정 규칙은 실행 전에 커밋했습니다. 결과는, 다섯 수준 중 0.2 한 곳에서만 DQN이 높았습니다. 이웃한 수준에서는 반대였기 때문에, 미리 정한 규칙에 따라 고립된 한 점으로만 읽습니다. 그리고 이 한 점도 다음 슬라이드에서 보실 이유로 설명됩니다.");
});

// 10 ── 틀 변동
add("결과", "CONTENT", (s) => {
  s.addText("답변 틀이 바뀌면 순위가 뒤집힌다", { placeholder: "title" });
  const stat = [["0.004", "train 틀에서 1위와 4위 규칙의 보상 차이"], ["0.61", "val 틀에서 벌어진 차이. 순위도 뒤집혔습니다"]];
  stat.forEach(([n, d], i) => {
    const y = 1.6 + i * 2.2;
    card(s, 0.6, y, 3.9, 2.0, C.background2, `flip-${i + 1}`);
    txt(s, n, { x: 0.85, y: y + 0.12, w: 3.4, h: 0.95, fontSize: 48, bold: true, color: i === 0 ? C.accent3 : C.accent2, valign: "middle" });
    txt(s, d, { x: 0.85, y: y + 1.1, w: 3.4, h: 0.8, fontSize: 14 });
  });
  const labels = ["train 틀", "val 틀"];
  s.addChart(pres.ChartType.bar, [
    { name: "train 1위 규칙: 소형 LLM → 다시 묻기", labels, values: [-1.018, -1.066] },
    { name: "train 4위 규칙: 못 읽을 때만 중형 LLM", labels, values: [-1.022, -0.458] },
  ], { x: 4.8, y: 1.55, w: 7.93, h: 4.3, ...AX, barDir: "col", barGrouping: "clustered", barGapWidthPct: 70,
    chartColors: [H.accent3, H.accent2], showValue: true, dataLabelFormatCode: "0.000", dataLabelPosition: "outEnd", catAxisLabelPos: "low",
    showLegend: true, legendPos: "b", valAxisMinVal: -1.2, valAxisMaxVal: 0, valAxisLabelFormatCode: "0.0",
    showTitle: true, title: "재확인 비용 0.2: 같은 두 규칙의 보상", objectName: "flip-chart" });
  card(s, 0.6, 5.95, 12.13, 0.75, C.text2, "unit");
  txt(s, "불확실성의 단위는 가구가 아니라 답변 틀입니다. val·test의 틀은 속성당 2~10개뿐이라 우열을 확정할 수 없습니다.", { x: 0.9, y: 5.95, w: 11.5, h: 0.75, fontSize: 16, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("0.2에서 왜 DQN이 이겼는지 들여다봤습니다. train에서 상위 규칙들의 보상은 0.004 차이로 붙어 있었습니다. 1위로 뽑힌 규칙은 val에서 마이너스 1.07로 나빴고, 4위였던 규칙은 val에서 마이너스 0.46으로 DQN보다 높았습니다. 즉 DQN이 좋아서가 아니라 근소한 차이로 뽑힌 규칙이 val에서 운이 나빴던 것입니다. 더 중요한 점은, 같은 규칙인데 답변 틀 묶음이 바뀌면 보상이 0.5 넘게 달라진다는 것입니다. 가구는 1만 개여도 답변 틀은 속성당 두 개에서 열 개뿐입니다. 불확실성의 단위는 가구가 아니라 틀이고, 이 틀 수로는 우열을 확정할 수 없습니다.");
});

// 11 ── 원인 진단
add("결과", "CONTENT", (s) => {
  s.addText("원인은 비용 수준에 따라 달랐다", { placeholder: "title" });
  const rows = [
    [HEAD("재확인 비용"), HEAD("train 규칙"), HEAD("train DQN"), HEAD("val 규칙"), HEAD("val DQN"), HEAD("읽기")],
    [cell("0.04"), cell("−0.252"), cell("−0.548"), cell("−0.189"), cell("−0.443"), cell("학습 문제", { bold: true, color: C.accent2 })],
    [cell("0.1"), cell("−0.517"), cell("−0.699"), cell("−0.417"), cell("−0.604"), cell("학습 문제", { bold: true, color: C.accent2 })],
    [cell("0.2"), cell("−0.975"), cell("−0.809"), cell("−1.066"), cell("−0.672"), cell("규칙 선택의 운")],
    [cell("0.4"), cell("−1.048"), cell("−0.919"), cell("−0.458"), cell("−0.809"), cell("틀 이동", { bold: true, color: C.accent1 })],
    [cell("0.8"), cell("−1.048"), cell("−0.925"), cell("−0.458"), cell("−0.867"), cell("틀 이동", { bold: true, color: C.accent1 })],
  ];
  s.addTable(rows, { x: 0.6, y: 1.6, w: 8.0, colW: [1.35, 1.25, 1.25, 1.25, 1.25, 1.65], rowH: 0.44, border: BORDER, objectName: "diag-table" });
  card(s, 0.6, 4.55, 8.0, 2.1, C.background2, "two-causes");
  txt(s, [
    { text: "다시 묻기가 쌀 때 — 학습 문제. ", options: { bold: true, color: C.accent2 } },
    { text: "DQN이 자기가 학습한 틀에서도 규칙보다 낮습니다.", options: { breakLine: true, paraSpaceAfter: 8 } },
    { text: "다시 묻기가 비쌀 때 — 틀 이동. ", options: { bold: true, color: C.accent1 } },
    { text: "train에서는 DQN이 높지만 val에서 뒤집힙니다. ‘못 읽을 때만 중형 LLM’ 규칙이 train 틀 −1.05, val 틀 −0.46입니다." },
  ], { x: 0.85, y: 4.7, w: 7.5, h: 1.8, fontSize: 15 });
  card(s, 8.9, 1.6, 3.83, 5.05, C.background2, "explanations");
  txt(s, "가능한 설명 (확정은 아님)", { x: 9.15, y: 1.75, w: 3.35, h: 0.45, fontSize: 16, bold: true, valign: "middle" });
  const ex = [
    ["LLM 해석기의 과신", "애매한 답의 44~51%를 틀린 값으로 확신"],
    ["비용 구조", "기본 설정에서 다시 묻기(0.04)가 중형 LLM(0.05)보다 쌈"],
    ["DQN의 탐색·최적화", "같은 행동만 쓰는 손으로 쓴 정책이 차이의 63~97%를 회복"],
  ];
  ex.forEach(([h, d], i) => {
    const y = 2.4 + i * 1.4;
    badge(s, i + 1, 9.15, y);
    txt(s, h, { x: 9.72, y, w: 2.85, h: 0.44, fontSize: 14, bold: true, valign: "middle" });
    txt(s, d, { x: 9.72, y: y + 0.46, w: 2.85, h: 0.85, fontSize: 14 });
  });
  s.addNotes("val에서 DQN이 낮은 이유가 학습 실패인지, 틀이 달라서인지를 구분하려고 train 틀에서도 평가했습니다. 결과는 비용 수준에 따라 갈립니다. 다시 묻기가 쌀 때는 DQN이 자기가 학습한 틀에서도 규칙보다 낮습니다. 학습 문제입니다. 다시 묻기가 비쌀 때는 train에서는 DQN이 높은데 val에서 뒤집힙니다. 중형 LLM에 맡기는 규칙이 train 틀에서는 나쁘고 val 틀에서는 좋았기 때문입니다. 가능한 설명은 세 가지인데, 원인으로 확정한 것은 아닙니다. LLM 해석기가 애매한 답을 확신하고 틀리게 읽는다는 점, 다시 묻기가 LLM보다 싸게 설정됐다는 점, 그리고 DQN의 탐색과 최적화 문제입니다. train 평가는 DQN이 학습한 데이터 위에서 한 것이라 DQN에 유리하다는 점도 감안해야 합니다.");
});

// 12 ── 결론과 한계
add("결론", "STATEMENT", (s) => {
  s.addText("결론과 한계", { placeholder: "title" });
  txt(s, "RL이 단순 규칙보다 낫다는 증거를 얻지 못했습니다. 이 틀 수로는 우열을 확정할 수 없습니다. 같다면 단순한 쪽을 택합니다.", { x: 0.6, y: 1.5, w: 12.13, h: 1.35, fontSize: 26, bold: true, color: C.background1, valign: "middle" });
  txt(s, "‘RL로는 안 된다’는 주장이 아닙니다. 증거가 가리키는 것은 ‘우리가 학습한 DQN이 더 좋은 정책을 찾지 못했다’입니다.", { x: 0.6, y: 2.95, w: 12.13, h: 0.7, fontSize: 16, color: C.accent4, valign: "middle" });
  const cols = [
    ["발견", ["사전 baseline 3종보다는 test 19개 틀 전부에서 높음", "사전 가설 H1(비용 절감)은 미달", "val에서 튜닝한 규칙과 손으로 쓴 정책이 DQN보다 높음", "다시 묻기 비용을 바꿔도 DQN 우세 구간 없음"]],
    ["한계", ["답변 틀이 속성당 2~10개뿐", "DQN은 비용 수준별로 재튜닝하지 않음", "이탈을 고정 비용으로 근사", "튜닝한 규칙은 test에서 평가하지 않음", "go/no-go 기준 2 미달에도 진행"]],
  ];
  cols.forEach(([h, items], i) => {
    const x = 0.6 + i * 6.22;
    card(s, x, 3.9, 5.91, 2.8, C.background2, `closing-${i + 1}`);
    txt(s, h, { x: x + 0.3, y: 4.02, w: 5.3, h: 0.45, fontSize: 18, bold: true, color: C.accent1, valign: "middle" });
    txt(s, bullets(items, { paraSpaceAfter: 4 }), { x: x + 0.3, y: 4.55, w: 5.3, h: 2.05, fontSize: 15 });
  });
  s.addNotes("결론입니다. 강화학습이 단순한 규칙보다 낫다는 증거를 얻지 못했습니다. 그리고 지금의 답변 틀 수로는 우열을 확정할 수도 없습니다. 같다면 단순한 쪽을 택하는 것이 맞습니다. 다만 이것은 강화학습으로는 안 된다는 주장이 아닙니다. 증거가 가리키는 것은 우리가 학습한 DQN이 더 좋은 정책을 찾지 못했다는 것입니다. 전체 환경의 최적값은 모르기 때문에 규칙이 최적에 가깝다고도 말할 수 없습니다. 한계도 분명합니다. 답변 틀 수가 적고, DQN은 비용 수준별로 재튜닝하지 않았고, 사용자 이탈을 고정 비용으로 근사했습니다. 또 사전 기준 하나가 미달이었는데도 진행했다는 점을 밝혀 둡니다.");
});

// 13 ── 향후 연구
add("결론", "CONTENT", (s) => {
  s.addText("향후 연구", { placeholder: "title" });
  const items = [
    ["답변 틀 수를 늘린 평가 세트", "지금 모든 비교의 병목입니다. 틀 단위로 신뢰구간을 낼 수 있어야 합니다"],
    ["확률적 이탈을 환경에 넣기", "다시 묻기가 쌓이면 대화가 끊겨 남은 보상을 잃는 구조. 고정 비용보다 현실적입니다"],
    ["DQN 학습 개선", "규칙 정책으로 초기화한 뒤 미세조정, 탐색 일정 조정. 원인이 탐색인지 최적화인지부터 구분"],
    ["매크로 행동 설계 완화", "다시 물을 대상을 속성 하나로 묶지 않기"],
  ];
  items.forEach(([h, d], i) => {
    const y = 1.6 + i * 1.28;
    card(s, 0.6, y, 8.1, 1.1, C.background2, `future-${i + 1}`);
    badge(s, i + 1, 0.85, y + 0.33);
    txt(s, h, { x: 1.5, y: y + 0.12, w: 7.0, h: 0.4, fontSize: 16, bold: true, valign: "middle" });
    txt(s, d, { x: 1.5, y: y + 0.54, w: 7.0, h: 0.48, fontSize: 14, valign: "middle" });
  });
  card(s, 9.0, 1.6, 3.73, 4.94, C.text2, "repo");
  txt(s, "재현 자료", { x: 9.28, y: 1.8, w: 3.2, h: 0.45, fontSize: 18, bold: true, color: C.background1, valign: "middle" });
  txt(s, bullets(["코드와 실행 기록: github.com/lh922j/RL-project", "사전에 고정한 규칙: configs/posthoc.yaml", "의사결정 로그: docs/decision_log.md", "자동 생성 판정 문서: docs/verdict.md", "테스트 98개"], { color: C.background2 }), { x: 9.28, y: 2.4, w: 3.2, h: 4.0, fontSize: 14, color: C.background2 });
  s.addNotes("향후 연구는 우선순위 순으로 네 가지입니다. 첫째, 답변 틀 수를 늘린 평가 세트를 만드는 것입니다. 지금 모든 비교의 병목입니다. 둘째, 사용자 이탈을 확률적으로 환경에 넣는 것입니다. 다시 묻기가 쌓이면 대화가 끊기는 구조에서는 강화학습이 값을 할 가능성이 있습니다. 셋째, DQN 학습을 개선하는 것입니다. 규칙 정책으로 초기화하고 미세조정하는 방법이 있습니다. 넷째, 매크로 행동의 제약을 푸는 것입니다. 코드와 사전에 고정한 규칙, 의사결정 로그는 모두 저장소에 있습니다. 감사합니다.");
});

// ── 조립 ─────────────────────────────────────────────────────────
let current = null;
slides.forEach((sl, i) => {
  if (ONLY && ONLY !== i + 1) return;
  if (!ONLY && sl.section !== current) { pres.addSection({ title: sl.section }); current = sl.section; }
  const s = ONLY ? pres.addSlide({ masterName: sl.master }) : pres.addSlide({ masterName: sl.master, sectionTitle: sl.section });
  sl.build(s);
});

(async () => {
  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  // 한글이 단어 중간에서 줄바꿈되지 않도록 문단에 latinLnBrk="0"을 넣는다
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
      // 한글은 테마의 동아시아 글꼴을 따른다 — 비워 두면 뷰어마다 다른 글꼴로 대체된다
      const xml = (await f.async("string")).replace(/<a:ea typeface="[^"]*"/g, `<a:ea typeface="${THEME.bodyFontFace}"`);
      out.file(name, xml, { createFolders: false });
    } else {
      out.file(name, await f.async("nodebuffer"), { createFolders: false });
    }
  }
  fs.writeFileSync(OUT, await out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" }));
  console.log("written", OUT, ONLY ? `(slide ${ONLY})` : `(${slides.length} slides)`);
})();
