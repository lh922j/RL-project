# 심층강화학습 프로젝트 계획: 복지서비스 자격 탐색 에이전트

> 페르소나 시뮬레이터와 공공 복지서비스 데이터를 결합하고, 질문 선택과 LLM 해석기 라우팅을 하나의 RL 행동 공간에서 학습하는 에이전트
> 최초 작성 2026-10-31 · v3 (외부 리뷰 반영) · 실행 환경: MacBook Air M4 (16GB)
> 제안서: `Downloads/프로젝트 제안서_수정v2.docx`와 내용이 같다.

### 변경 이력
- **v2** (자체 심사): 가설 추가, 사람 작성 test 세트, MDP 보완(추천 규칙·이관 보상·정규화), PPO 제외
- **v3** (외부 리뷰)
  - Golovin & Krause 서술 정정: 비균일 비용은 이득/비용 비율 greedy로 이미 다룸. 노이즈 하 정보이득 greedy의 약점은 Golovin, Krause & Ray (2010). decision-region 문제(Javdani et al., 2014)로 재규정
  - FrugalGPT는 cascade, RouteLLM은 지도학습 라우터로 정정. 차별점을 "멈춤 기준 = 답변 품질 vs 하류 결정 가치"로 재서술
  - confirm은 대화 관리의 표준 행동, 새 행동은 reparse뿐이라고 명시
  - 선행연구 추가: Janisch et al. (2019), Krale et al. (2023), UoT (2024)
  - "학습 vs 계획" 논리 수정, **1-step VoI(학습 추정 모델) baseline 필수화**
  - belief-MDP → "관측 요약 특징 위의 model-free POMDP 근사", 속성별 답변 슬롯
  - 가설 수치를 사전 고정 δ와 실측값 기반으로 변경, H2를 경험적 대조로 변경
  - 범위 재분류: MCTS·사람 작성 세트·λ 조건부 정책은 확장
  - 방법론·데이터 출처 참고문헌 추가

---

## 1. 문제 정의

시민(페르소나)이 "받을 수 있는 지원이 있나요?"라고 묻는다. 에이전트는 **최소한의 질문과 비용으로** 자격 조건을 파악해 받을 수 있는 서비스를 추천한다.

- 페르소나 속성은 숨겨져 있고, 질문을 통해서만 알아낼 수 있다.
- 사용자 답변은 자유서술이므로 해석이 필요하다. 해석기 선택(라우팅)이 비용과 정확도의 트레이드오프를 만든다.

## 2. 선행연구와 차별점

| 분야 | 연구 | 본 연구와의 관계 |
|---|---|---|
| 적응형 정보 수집 | Golovin & Krause (2011) [1] | 관측이 정확하면 greedy가 근사 보장. 비균일 비용은 이득/비용 비율 greedy로 처리 |
| 노이즈 하 능동 학습 | Golovin, Krause & Ray (2010) [2] | 노이즈가 있으면 정보이득 기반 greedy(GBS)가 크게 나빠질 수 있음 → EC² |
| 결정 영역 식별 | Javdani et al. (2014) [3] | 본 문제는 가설 식별이 아니라 자격 집합 결정(decision-region) |
| 비용 있는 특성 획득 | Shim et al. (2018) [4], **Janisch et al. (2019) [5]** | DQN으로 특성을 순차 획득. 획득 값은 정확하다고 가정 (S3의 직계 선행) |
| 능동 측정 RL | Krale et al. (2023) [6] | 측정 비용 지불 여부 결정. 측정 결과에 노이즈 없음 |
| POMDP 대화 관리 | Williams & Young (2007) [7] | 인식 오류를 관측 노이즈로 다룸. 명시적 확인(confirm)은 표준 행동 |
| LLM 질문 계획 | UoT, Hu et al. (2024) [8] | LLM의 정보이득 기반 질문 계획 |
| LLM cascade·라우터 | FrugalGPT [9], RouteLLM [10] | cascade(답변 품질 기준 순차 결정) / 지도학습 라우터 |

**차별점**: 재확인은 대화 관리에서 가져오고, 새로 두는 행동은 **reparse**(이미 받은 답변을 더 비싼 해석기로 다시 읽기)다. reparse 경로는 cascade와 같지만, **멈춤 기준을 답변 품질이 아니라 하류 결정 가치로 학습**한다.

### 학습과 계획의 관계
RL도 같은 시뮬레이터에서 학습하므로 "모델을 모른다"는 이유만으로 계획보다 낫다고 주장할 수 없다. 비교군:
- (a) train 상호작용으로 추정한 모델 위의 **1-step VoI** (학습 모델 + 얕은 계획) — 필수
- (b) 진짜 모델을 쓰는 POMCP 계열 MCTS [14] (근사 상한, 턴당 시뮬레이션 수 고정) — 확장
- 진짜 상한은 축소판 DP뿐이다.

RL의 주장은 (a)보다 높은 가치를 (b)에 가까운 수준으로 매 턴 신경망 1회 추론으로 얻는다는 것(계산의 상각)이다.

## 3. 가설

효과 크기 기준 δ는 파일럿 실험의 seed 간 표준편차의 2배로 본 실험 전에 고정한다.

- **H1 (라우팅)**: 파서 비용 비율이 클수록, 소득 경계 가구가 많을수록 RL 라우팅의 이득이 커진다. 주 비교 지점(비용 비율 = 소형·중형 해석기의 M4 실측 지연 비율, 경계 비율 = 데이터 실측값)에서 RL은 1-step VoI와 임계값 라우팅보다 같은 F1에서 평균 비용을 δ 이상 줄인다.
- **H2 (음성 대조)**: 균일 비용·노이즈 없음 조건에서 RL 질문 정책과 정보이득 greedy의 가치 차이는 95% 신뢰구간에서 유의하지 않다. 경험적 대조이며 이론 보장으로 주장하지 않는다.
- **H3 (상각)**: 축소판에서 DP 최적값 대비 갭을 측정하고, 확장판에서 RL은 1-step VoI보다 높은 가치를 고정 시뮬레이션 수 MCTS보다 짧은 추론 시간으로 낸다.

H1이 기각되면 "고정 규칙 라우팅으로 충분한 조건"을 Pareto 영역 지도로 정리한다.

---

## 4. 데이터

| 구분 | 데이터 | 상태 |
|---|---|---|
| 서비스 규칙 | 한국사회보장정보원 중앙부처 복지서비스 OpenAPI [D1] (461개, 2026-10-31 조회) | 목록 461개 완료, 상세 99개 (일일 100건 한도, 판정 가능성 높은 순 수집) |
| 시민 | Nemotron-Personas-Korea [D2] (CC BY 4.0, 만 19~99세 100만 명) | 샤드 1개(11만 명) 사용 중. `housing_type`은 건물 유형이며 점유 형태 없음 |
| 가구 보강 | 기준중위소득 [D3], 주거실태조사 [D4], 가계금융복지조사 [D5], 출생통계 [D6] | 완료 (`configs/augment_priors.yaml`, `calibrate.py`) |
| 답변 | 템플릿 + LLM 패러프레이즈, 애매함 4유형, 해석기와 다른 계열 모델로 생성 | 예정 |
| 해석기 출력 | 규칙 / 소형 LLM / 중형 LLM (mlx-lm 4bit 로컬), 신뢰도와 실측 지연 | 예정 |
| 사람 작성 test 세트 (확장) | 3명 이상, 약 100개. 최종 평가 전용 | 예정 |

### 정답의 성격
정답은 **공식 선정기준을 근사한 규칙**에서 계산한다. 근사·제외 조건은 `services.jsonl`의 `dropped_conditions`로 기록하고 정량 보고한다.

### 분할
가구 단위 train / val / test, test 1만 가구 이상. 답변 풀도 분할별 분리. 기준중위소득 경계 가구는 층화 샘플링.

---

## 5. MDP 정의

진짜 속성이 관측되지 않으므로 POMDP다. 사후분포를 계산하려면 파서 오류 모델이 필요하므로 계산하지 않고, **관측 이력의 요약 특징 위에서 model-free로 근사**한다.

### State
- 속성별 답변 슬롯(최대 3개): 슬롯마다 해석기별 파싱 값·신뢰도, 해석기 간 일치 여부
- 후보 서비스 요약: 자격 확정 / 불가 / 미결정 수, 미결정 서비스가 의존하는 속성 마스크
- 누적 질문 수와 누적 비용

### Action
| 행동 | 설명 | 비용 |
|---|---|---|
| `ask(k)` | 속성 k 질문, 규칙 파서로 해석 | c_q |
| `reparse(k, j, m)` | 속성 k의 j번째 답변을 소형(s)·중형(M) LLM으로 재해석 — **새 행동** | c_s < c_M |
| `confirm(k)` | 명시적 재확인, 새 답변 슬롯 추가 — 대화 관리 표준 행동 [7] | c_confirm |
| `recommend` | 종료, 결정 규칙으로 추천 집합 산출 | — |
| `handoff` | 상담원 이관 후 종료 | h |

- **추천 결정 규칙**: p_s = P(자격 | 파싱 값, 사용 해석기, 신뢰도)를 train 가구로 학습한 보정 분류기(스무딩 포함)로 추정. p_s > λ_fp / (1 + λ_fp + λ_fn)이면 추천 (정규화 전 기준 기대 보상 최대화). **같은 추정기를 모든 비교군에 제공.**
- 무효 행동은 action masking [15].

### Reward
- 종료 보상: R = (TP − λ_fp·FP − λ_fn·FN) / max(1, |E|). 분모가 확률변수라 위 임계값은 정규화 후 근사 최적.
- 단계 보상: 행동 비용의 음수 (실측 지연 또는 API 가격 비율).
- 이관: 상담원이 확률 ρ(0.95)로 정답 추천, 비용 h는 sweep.
- λ_fp = 1, λ_fn ∈ {1, 2, 4} 세 운영 지점에서 각각 학습. λ 조건부 정책(UVFA [16])은 확장.

---

## 6. 알고리즘

| 단계 | 설정 | 알고리즘 | 비고 |
|---|---|---|---|
| S1 | 축소판: 서비스 6개, 속성 4개, 노이즈 없음 | DP(정책 반복) + 같은 환경 Q-learning·SARSA·DQN | 구현 검증, 기여 아님 |
| 주 실험 | 확장판: 판정 가능 서비스 30~50개, 파싱 노이즈, 라우팅 | DQN [11] + Double [12] + Dueling [13] + masking [15] | |
| 비교 (필수) | 확장판 | 1-step VoI (train 추정 모델) | 가장 강한 비학습 비교군 |
| 비교 (확장) | 확장판 | POMCP 계열 MCTS [14] (진짜 모델) | 근사 상한 |

**PPO 제외 이유**: 행동이 이산이고 masking이 필요하며, 캐시 기반 환경에서 replay buffer로 경험을 재사용하는 off-policy value-based 방법이 표본 효율이 좋다.

---

## 7. 실험 계획

### Baseline
1. 모든 속성 질문 + 규칙 파서
2. 정보이득 greedy
3. 결정트리 질문 정책
4. 파서 고정(규칙) + RL 질문 정책
5. 파서 고정(중형 LLM) + RL 질문 정책
6. 신뢰도 임계값 라우팅 (FrugalGPT식 cascade, val 튜닝)
7. **1-step VoI (학습 추정 모델)** — 가장 강한 비학습 비교군
8. MCTS (확장)

### 시나리오
| 구분 | 시나리오 | 가설 |
|---|---|---|
| 필수 | S1 정확성: 축소판 DP 대비 RL 가치 | — |
| 필수 | S2 라우팅 효과: 비용 비율(1~10) × 경계 비율 격자, Pareto front | H1 |
| 필수 | S3 음성 대조: 균일 비용·노이즈 없음, RL vs 정보이득 greedy | H2 |
| 확장 | S4 상각: MCTS와 가치·턴당 추론 시간 | H3 |
| 확장 | S5 강건성: 애매함 유형 비율 변화, 사람 작성 세트 | — |

### 지표
추천 F1, 평균 질문 수, 평균 파싱 비용, 이관률, 비용–F1 Pareto 곡선, DP 대비 가치 갭, 턴당 추론 시간

### 프로토콜
- 조기 종료와 HPO(Optuna [17])는 val에서만. 학습 기법과 임계값 baseline에 같은 trial 예산
- test는 최종 1회
- 10 seed, 같은 가구·같은 답변 샘플로 쌍체 비교. IQM과 stratified bootstrap 95% CI [18]
- 비용 환율에 대한 결론의 민감도 보고

---

## 8. 범위

| 구분 | 내용 |
|---|---|
| 필수 | DP 검증, DQN, baseline 1~7(1-step VoI 포함), S1~S3 |
| 확장 | MCTS(S4), 사람 작성 세트 100개(S5), λ 조건부 정책, 서비스 50개 이상, 데모 챗봇 |
| 제외 | PPO, LLM 파인튜닝, 학습 중 실시간 LLM 호출 |

## 9. 일정 (4주안, 11/2 ~ 11/29)

| 주 | 작업 |
|---|---|
| 1 | 상세 수집 마무리, 규칙 변환·검수, **go/no-go 점검**, 답변 생성 시작 |
| 2 | 답변·해석기 캐싱, 시뮬레이터 환경, baseline(1-step VoI 포함), 축소판 DP |
| 3 | DQN + 라우팅, S1~S3 |
| 4 | 확장(S4·S5) 가능한 만큼, 그래프, 보고서 |

## 10. Go / No-go 기준 (1주차)

1. **자격 분포**: 1인당 자격 서비스 수가 0이나 전체에 몰리지 않고, 대략 평균 2~10개에 분산이 있을 것
2. **해석기 간 정확도 차이**: 규칙 / 소형 / 중형 정확도가 애매함 유형별로 의미 있게 다를 것

하나라도 실패하면 A'안(범용 한국어 QA 라우팅) 또는 규칙이 있는 다른 공공 도메인으로 전환한다.

## 11. 리스크

| 리스크 | 대응 |
|---|---|
| 선정기준 구조화 오류 | 전수 수동 검수, 제외 조건 정량 보고 |
| 합성 변수(소득, 점유 형태) | 공식 통계로 보정, 한계 명시 |
| 순환 논증(애매함 유형 직접 설계) | 해석기와 다른 계열로 생성, 유형 비율 강건성, 사람 작성 세트 |
| RL ≈ 1-step VoI | 그 자체가 결과. 조건 지도로 정리 |
| API 일일 한도 | 판정 가능성 우선 수집 |
| 일정 압박 | 필수/확장 분리 |

---

## 참고문헌

1. D. Golovin, A. Krause. Adaptive Submodularity: Theory and Applications in Active Learning and Stochastic Optimization. JAIR 42:427–486, 2011.
2. D. Golovin, A. Krause, D. Ray. Near-Optimal Bayesian Active Learning with Noisy Observations. NeurIPS 2010.
3. S. Javdani et al. Near Optimal Bayesian Active Learning for Decision Making. AISTATS 2014, PMLR 33:430–438.
4. H. Shim, S. J. Hwang, E. Yang. Joint Active Feature Acquisition and Classification with Variable-Size Set Encoding. NeurIPS 2018.
5. J. Janisch, T. Pevný, V. Lisý. Classification with Costly Features Using Deep Reinforcement Learning. AAAI 2019, 33(01):3959–3966.
6. M. Krale, T. D. Simão, N. Jansen. Act-Then-Measure: Reinforcement Learning for Partially Observable Environments with Active Measuring. ICAPS 2023, 212–220.
7. J. D. Williams, S. Young. Partially Observable Markov Decision Processes for Spoken Dialog Systems. Computer Speech & Language 21(2), 2007.
8. Z. Hu et al. Uncertainty of Thoughts: Uncertainty-Aware Planning Enhances Information Seeking in LLMs. NeurIPS 2024.
9. L. Chen, M. Zaharia, J. Zou. FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance. arXiv:2305.05176, 2023.
10. I. Ong et al. RouteLLM: Learning to Route LLMs from Preference Data. ICLR 2025.
11. V. Mnih et al. Human-level Control through Deep Reinforcement Learning. Nature 518:529–533, 2015.
12. H. van Hasselt, A. Guez, D. Silver. Deep Reinforcement Learning with Double Q-learning. AAAI 2016.
13. Z. Wang et al. Dueling Network Architectures for Deep Reinforcement Learning. ICML 2016.
14. D. Silver, J. Veness. Monte-Carlo Planning in Large POMDPs. NeurIPS 2010.
15. S. Huang, S. Ontañón. A Closer Look at Invalid Action Masking in Policy Gradient Algorithms. FLAIRS 2022.
16. T. Schaul et al. Universal Value Function Approximators. ICML 2015.
17. T. Akiba et al. Optuna: A Next-generation Hyperparameter Optimization Framework. KDD 2019.
18. R. Agarwal et al. Deep Reinforcement Learning at the Edge of the Statistical Precipice. NeurIPS 2021.

### 데이터 출처
- [D1] 한국사회보장정보원. 중앙부처 복지서비스 OpenAPI. https://www.data.go.kr/data/15090532/openapi.do (2026-10-31 조회)
- [D2] NVIDIA. Nemotron-Personas-Korea v1.0. https://huggingface.co/datasets/nvidia/Nemotron-Personas-Korea (2026-10-31 조회)
- [D3] 보건복지부. 2026년도 기준 중위소득 (제77차 중앙생활보장위원회 의결, 2025)
- [D4] 국토교통부. 2024년도 주거실태조사 결과 (2025)
- [D5] 국가데이터처·한국은행·금융감독원. 가계금융복지조사 (2024, 2025)
- [D6] 국가데이터처. 2025년 출생통계 (2026)
