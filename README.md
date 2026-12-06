# welfare-rl — 복지서비스 자격 탐색 에이전트

질문하고, 자유 서술 답변을 해석해, 받을 수 있는 복지서비스를 추천하는 에이전트.
무엇을 물을지 · 어떤 해석기로 읽을지 · 다시 물을지 · 언제 멈출지를 강화학습으로 학습하고, 그것이 정말 필요한지 검증했다.

- 환경: MacBook Air M4 16GB, uv, Python 3.12
- 저장: Parquet · JSONL · YAML (DB 서버 없음)
- LLM 출력은 전부 캐싱. 학습 · 평가 중 LLM 호출 없음

## 1. 결론

**강화학습은 해석기가 부정확할 때 빈틈을 메웠고, 해석기가 좋아지자 단순한 규칙으로 충분했다.**

| 방법 | val 보상 | 찾아낸 지원 | 비고 |
|---|---|---|---|
| 상용 해석기(Luna) + 못 읽으면 다시 묻기 | **+0.12 ~ +0.24** | 94% | 사후 확인, 학습 없음 |
| Actor-Critic (10 seed) | −0.078 | 92% | 평균은 규칙 이상, 답변 틀 기준 불명 |
| 튜닝한 규칙 (못 읽으면 다시 묻기) | −0.189 | 83% | LLM 미사용 |
| DQN + 시연 학습 | −0.222 | 81% | 교사 정책 수준 회복 |
| 매크로 DQN | −0.443 | 72% | 더 좋은 정책을 찾지 못함 |

- 민감한 실제 상담 데이터: 외부 전송 불가 → 로컬 모델 → 강화학습이 유효 (92%)
- 공개 · 합성 데이터(이번 실험): 상용 API 사용 가능 → 상용 해석기 + 단순 규칙이 최고 (94%)
- 기준: val 2,000가구, 재확인 비용 0.04
- 위 표는 모두 **val 탐색**. test로 확인한 것은 5-1절뿐

## 2. 파이프라인

![파이프라인](docs/figures/pipeline.png)

- 붉은 테두리: 가드레일이 걸린 단계
- 점선: 결과를 본 뒤 추가한 사후 확인
- 원본: [docs/pipeline.mmd](docs/pipeline.mmd) (Mermaid)

| 단계 | 모듈 | 하는 일 |
|---|---|---|
| households | `data.households` | 페르소나에 가구 속성 보강 |
| rules | `rules.build` | 규칙 검사 후 내보내기 |
| answers | `answers.generate` | 답변 틀 생성 |
| corpus | `answers.corpus` | 틀에 숫자를 채워 문장 구성 |
| parses | `parsers.run` | 해석기 출력 캐싱 |
| 학습 | `agents.dqn`, `agents.a2c` | DQN, Actor-Critic |
| 평가 | `eval.*` | val 평가, test 1회, 판정 |

하네스 러너: 단위 테스트 → 단계 실행 → 게이트 확인. 실패하면 중단.

## 3. 문제 정의

**전제**: 해석 수단마다 비용과 정확도가 다르다.

| MDP | 내용 |
|---|---|
| 상태 | 답변 이력, 해석기별 값 · 신뢰도, 서비스별 판정. 589차원, 부분 관측 |
| 행동 | 매크로 6개: 다음 질문 / 1.7B로 다시 읽기 / 8B로 다시 읽기 / 다시 묻기 / 추천 / 이관 |
| 보상 | 종료 시 `(TP − FP − 2·FN) / 자격 서비스 수` |
| 비용 | 질문 0.02, 다시 묻기 0.04, 1.7B 0.01, 8B 0.05, 이관 1.5 |

- 행동 98개 → 6개: 평면 공간에서 학습 실패. 질문 순서는 greedy에 위임
- 추천 규칙(모든 정책 공통): 자격 확률 p > 0.25이면 추천
- 해석 비용 비율 1 : 5는 실측 지연(463ms : 2,309ms)

## 4. 데이터와 방법

| 구성 | 출처 | 규모 |
|---|---|---|
| 서비스 규칙 | 한국사회보장정보원 복지서비스 OpenAPI | 461개 → 규칙 34개 |
| 가구 | NVIDIA Nemotron-Personas-Korea (CC BY 4.0) | 11만 |
| 보정 | 기준중위소득, 주거실태조사, 가계금융복지조사, 출생통계 | — |
| 답변 | 로컬 LLM Gemma 4 (말투) + 코드 (숫자) | 3,888문장 |
| 해석기 | 규칙, 로컬 LLM Qwen3 1.7B · 8B | 3종 |

| 학습 단계 | 방법 |
|---|---|
| 축소판 검증 | 정책 반복, 가치 반복, MC, Sarsa, Q-learning, Dyna-Q |
| 본 환경 | DQN (Double, Dueling, 마스킹, 3-step) |
| 개선 | DQN + 시연 학습, Actor-Critic (GAE) |

**모델 선택**
- 해석기를 로컬로 둔 이유: 생성 모델과 계열 분리, 토큰 확률로 신뢰도 계산, 실측 지연으로 비용 정의
- 답변 생성: 상용 API를 검토했으나 확정 없이 로컬로 대체 (진행상의 사정)
- 상용 해석기와의 비교는 결과를 본 뒤에 수행 (5-4절)

**평가 절차**
1. 가설 · 판정 기준을 실행 전에 기록 (`configs/hypotheses.yaml`, `configs/posthoc.yaml`)
2. 선택은 val에서만
3. test는 1만 가구로 1회 평가 후 잠금
4. 판정은 코드가 수행 (`eval/verdict.py`)

**가드레일**: soft(경고)로 시작 → 경고 0건 유지 시 hard(차단)로 승격. 이력은 `configs/guardrails.yaml`

## 5. 결과

### 5-1. test (사전 등록, 1회 평가)

| 정책 | 보상 | F1 |
|---|---|---|
| 오라클 (상한) | +0.561 | 1.000 |
| **매크로 DQN** (5 seed) | **−0.279** | 0.790 |
| 임계값 cascade | −0.569 | 0.750 |
| VoI 휴리스틱 | −0.572 | 0.749 |
| greedy | −0.821 | 0.619 |
| 8B 모델 고정 | −0.945 | 0.728 |
| 평면 DQN (98행동) | −1.101 | — |

| 사전 기준 | 판정 |
|---|---|
| 가구당 자격 서비스 수 2~10 | 통과 (3.36) |
| 해석기 정확도 차이 8B − 규칙 ≥ 0.15 | **미달** (0.107). 미달인데 진행 |
| H1: 같은 정확도에서 비용 절감 | **미달** |
| 사전 지정 비교군 대비 우위 | 통과 (+0.666) |

### 5-2. 진단 (val)

- 튜닝한 단순 규칙(−0.189)과 손으로 쓴 매크로 정책(−0.243)이 DQN(−0.443)보다 높음
- 원인: 행동 공간이 아니라 DQN의 학습 문제 (손으로 쓴 정책이 차이의 63~97% 회복)
- 답변 틀이 바뀌면 순위가 뒤집힘. val · test 틀은 속성당 2~10개

### 5-3. 개선 (val)

| 변형 | val 보상 | 읽기 |
|---|---|---|
| Actor-Critic | −0.078 (10 seed) | 평균은 규칙 이상 |
| DQN + 시연 사전학습 + 마진 손실 | −0.222 | 교사 수준 회복 |
| Actor-Critic + 행동 복제 초기화 | −0.241 | seed 하나 붕괴, 불안정 |
| DQN + 시연 버퍼 | −0.279 | 절반 회복 |
| DQN, 탐색 일정 변경 | −0.462 | 효과 없음 |

- Actor-Critic: 재확인 비용 0.1 · 0.2에서도 DQN보다 높고 규칙 이상
- 놓친 지원 0.60 → 0.29개 / 가구. 잘못 추천은 0.37 → 0.72개로 증가
- seed 편차 큼 (+0.061 ~ −0.292). 답변 틀 기준 우세 5 · 동률 6 · 열세 5

### 5-4. 전제 재검증: 상용 해석기 (사후 확인, val)

GPT-5.6 Luna로 train · val 2,284문장 해석. 약 0.18달러. test 미사용.

| 해석기 | 분명한 답 | 어려운 답 | 값 없는 답에서 확신한 오답 |
|---|---|---|---|
| 규칙 | 96% | 60% | 42% |
| 로컬 1.7B | 78% | 39% | 47% |
| 로컬 8B | 95% | 70% | 51% |
| GPT-5.6 Luna | 92% | 78% | **3%** |

| 정책 | 보상 | 찾아낸 지원 | 추천 정확도 |
|---|---|---|---|
| 규칙 → Luna → 다시 묻기 | +0.12 ~ +0.24 | 94% | 90% |
| Actor-Critic (로컬 해석기) | −0.078 | 92% | 82% |
| 규칙 → 다시 묻기 | −0.189 | 83% | 88% |
| Luna로 읽기만 | −0.80 ~ −0.54 | 73% | 79% |

- 차이는 정확도가 아니라 **모른다고 말하는 능력**
- 좋은 해석기를 써도 다시 묻기는 필요 (없으면 73%)
- Luna 환경에서 RL 재학습은 하지 않음

### 5-5. 축소판 검증

- DP 최적값 0.4760. 정책 반복 · 가치 반복 일치
- 20만 에피소드 갭: MC 0.1%, Sarsa 1.3%, Q-learning 2.4%, Dyna-Q 3.4%

## 6. 한계

- 답변 틀이 적어 우열 확정 불가 (속성당 2~10개)
- 5-2 ~ 5-4는 val 탐색. test로 확인하지 않음
- 상용 해석기 비교를 처음이 아니라 마지막에 수행
- 합성 가구, 생성 답변. 사람의 답변 라벨 검증(`golden/`) 미실행
- 규칙 34개. 재산 · 장애 등 조건 제외
- 사전 기준(해석기 정확도 차이) 미달에도 진행

**다음 단계**
- 상용 해석기 환경에서 RL 재학습, 답변 틀을 늘린 새 test로 확증
- 사람이 쓴 답변으로 검증
- 개인정보 제약 아래 쓸 수 있는 모델로 확장, 서비스 확대

## 7. 실행

```bash
uv sync
uv run pytest                                          # 테스트 98개
uv run python -m welfare_rl.pipeline                   # 데이터 → 규칙 → 답변 → 해석기 캐싱

uv run python -m welfare_rl.agents.small_ladder        # 축소판 검증
uv run python -m welfare_rl.agents.dqn --space macro --no-handoff --name macro_s0 --seed 0
uv run python -m welfare_rl.agents.a2c --name a1_s0 --seed 0

uv run python -m welfare_rl.eval.rl_extension evaluate # 개선 실험 비교
uv run python -m welfare_rl.eval.api_check policy      # 상용 해석기 정책 평가
uv run python -m welfare_rl.eval.verdict               # 사전 기준 판정
```

API 키(`DATA_GO_KR_API_KEY`, `OPENAI_API_KEY`)는 `.env`에 둔다 (git 제외).

## 8. 구조

```
configs/            속성 스키마, 규칙 원본, 가드레일, 가설 · 사후 분석 규칙
src/welfare_rl/
  data/             수집 · 보강 · 보정 · 분할
  rules/            규칙 DSL · 평가기
  answers/          답변 생성 · 코퍼스
  parsers/          규칙 · 로컬 LLM · 상용 API 해석기
  env/              MDP 환경
  agents/           비교 정책 · DQN · Actor-Critic · 축소판
  eval/             평가 · 판정 · 사후 분석
  guardrails/       가드레일
  pipeline.py       하네스 러너
golden/             답변 라벨 맹검 판정 프로토콜
```

| 문서 | 내용 |
|---|---|
| [docs/plan.md](docs/plan.md) | 계획, 선행 연구 |
| [docs/verdict.md](docs/verdict.md) | 사전 기준 판정 |
| [docs/results.md](docs/results.md) | test 수치, 탐색 결과 상세 |
| [docs/decision_log.md](docs/decision_log.md) | 의사결정 이력 |
| [docs/rl_extension.md](docs/rl_extension.md) | 시연 DQN, Actor-Critic, 축소판 |
| [docs/api_parser_check.md](docs/api_parser_check.md) | 상용 해석기 재검증 |
| [docs/confirm_cost.md](docs/confirm_cost.md) · [docs/cascade_tuning.md](docs/cascade_tuning.md) | 재확인 비용 실험, 규칙 튜닝 |
