# welfare-rl — 복지서비스 자격 탐색 에이전트

시민이 "받을 수 있는 지원이 있나요?"라고 물으면, 에이전트가 **최소한의 질문과 해석 비용으로** 가구 조건을 파악해 받을 수 있는 복지서비스를 추천한다.
시민의 답변은 자유 서술이라 해석이 필요하다. 에이전트는 **무엇을 물을지**와 함께 **답변을 어떤 해석기로 읽을지**(규칙 / 소형 LLM / 중형 LLM), **언제 다시 물을지**, **언제 멈출지**를 강화학습으로 배운다.

- 계획: [docs/plan.md](docs/plan.md) · 상세 결과: [docs/results.md](docs/results.md)
- 실행 환경: MacBook Air M4 16GB, LLM은 mlx-lm 로컬 실행 (학습 중 LLM 호출 없음, 전부 사전 캐싱)

---

## 1. 파이프라인

```mermaid
flowchart TD
    subgraph SRC["원천 데이터"]
        API["복지서비스 OpenAPI<br/>중앙부처 461개"]
        PER["Nemotron-Personas-Korea<br/>페르소나 11만 명"]
        STAT["공식 통계<br/>기준중위소득·주거실태조사<br/>가계금융복지조사·출생통계"]
    end

    API --> TRI["triage<br/>판정 가능 서비스 분류"]
    TRI --> RULES["rules<br/>규칙 34개 + 원문 인용"]
    PER --> HH["households<br/>가구 속성 보강"]
    STAT --> CAL["calibrate<br/>보강 분포 보정"] --> HH

    RULES --> G1{{"규칙 가드레일<br/>12종"}}
    HH --> G1
    G1 -->|통과| S1["s1<br/>축소판 DP vs Q-learning"]

    PER --> GEN["answers<br/>Gemma 4가 답변 틀 생성"]
    GEN --> G2{{"답변 가드레일<br/>수리 → 검사 → 칸별 확보율"}}
    G2 -->|통과| COR["corpus<br/>숫자 렌더링 → 3,888문장"]
    COR --> PAR["parses<br/>규칙 · Qwen3-1.7B · Qwen3-8B"]
    PAR --> G3{{"해석기 가드레일<br/>JSON·범위 위반 → 판단 불가"}}
    G3 --> PE["parse_eval<br/>go/no-go 기준 2"]

    G1 --> ENV
    G3 --> ENV["env<br/>MDP 시뮬레이터"]
    ENV --> BASE["baseline 5종<br/>+ 오라클·항상 이관"]
    ENV --> DQN["DQN<br/>평면 98행동 / 매크로 6행동"]
    BASE --> EVAL["eval.runner<br/>val 쌍체 평가"]
    DQN --> EVAL
    EVAL --> G4{{"에이전트 가드레일<br/>마스킹·턴 상한·근거 없는 추천"}}
    G4 --> FIN["eval.final<br/>test 1회 평가"]
    FIN --> LOCK[("LOCK<br/>재실행 금지")]

    classDef gate fill:#fff4d6,stroke:#c99a00;
    class G1,G2,G3,G4 gate;
```

각 단계는 하네스 러너가 차례로 실행한다. 시작 전에 단위 테스트를 돌리고, 단계마다 게이트(종료 코드·가드레일)를 확인해 실패하면 그 자리에서 멈춘다.

```bash
uv sync                                            # 의존성 설치 (dev / llm / rl 그룹 포함)
uv run python -m welfare_rl.pipeline               # 전체 실행
uv run python -m welfare_rl.pipeline --from parses # 특정 단계부터 (생성·해석은 이어하기 지원)
```

| 단계 | 모듈 | 하는 일 | 게이트 |
|---|---|---|---|
| households | `data.households` | 페르소나에 가구원 수·자녀·점유 형태·소득 보강 | 단위 테스트 |
| rules | `rules.build` | 규칙 원본 검사 후 `services.jsonl` 내보내기 | hard 위반 0 |
| s1 | `agents.small_mdp` | 축소판 DP 최적값과 Q-learning 비교 | — |
| answers | `answers.generate` | Gemma 4로 답변 틀·답변 생성 | 칸별 확보율 ≥ 50% |
| corpus | `answers.corpus` | 틀에 숫자를 렌더링해 분할별 코퍼스 구성 | — |
| parses | `parsers.run` | 해석기 3종 출력 캐싱 | 위반 출력은 판단 불가로 fallback |
| parse_eval | `parsers.evaluate` | 해석기 정확도, go/no-go 기준 2 | — |

학습과 평가는 별도 명령으로 실행한다.

```bash
uv run python -m welfare_rl.agents.dqn --space macro --no-handoff --name macro_nohandoff_s0 --seed 0
uv run python -m welfare_rl.eval.runner --policies threshold,voi,dqn:macro_nohandoff_s0 --split val -n 2000
uv run python -m welfare_rl.eval.final -n 10000    # test 1회 (잠금 파일이 있으면 거부)
```

---

## 2. 어떻게 만들었나

### 2-1. 데이터

| 구성 | 방법 |
|---|---|
| **서비스 규칙** | OpenAPI 461개 → 키워드로 판정 가능 후보 분류(약 66~166개) → 핵심 34개의 선정기준을 규칙 DSL로 작성. 조건마다 원문 인용, 근사한 조건과 버린 조건(재산·장애 등)을 기록 |
| **가구** | 페르소나에 없는 가구원 수·자녀 나이·점유 형태·소득을 조건부 샘플링. 청년·고령 자가율과 연령별 빈곤율을 공식 수치에 맞춰 이분 탐색으로 보정 |
| **답변** | LLM은 말투가 담긴 틀만 쓰고("겨우 {VALUE} 정도 버텨요"), 숫자는 코드가 애매함 유형에 맞게 채운다 → **정답값이 코드로 보장됨** |
| **해석기** | 규칙(정규식·키워드, 비용 0) / Qwen3-1.7B / Qwen3-8B. 생성 모델(Gemma)과 계열을 분리해 순환을 막음 |

답변의 애매함 유형은 네 가지다.

| 유형 | 예시 | 텍스트 정답 | 해결 행동 |
|---|---|---|---|
| clean | "월 230만 원이요" | 정확한 값 | 규칙 해석기로 충분 |
| hard | "연봉으로 치면 2,760만 원", "마흔다섯 살" | 정확한 값 (해석이 어려움) | **재해석** |
| vague | "200에서 300만 원 사이" | 구간 / 알 수 없음 | **재확인** |
| off | "제 월급만 120만 원이에요", 답변 회피 | 다른 대상의 값 / 없음 | 재확인 또는 이관 |

### 2-2. MDP

```mermaid
flowchart LR
    S(["관측<br/>속성×슬롯×해석기별 값·신뢰도<br/>서비스별 판정(참·거짓·모름)<br/>지금 추천 시 기대 점수"]) --> A{"매크로 행동 6개"}
    A -->|ask_next| Q["greedy가 고른<br/>가장 결정적인 속성 질문"]
    A -->|reparse_small / medium| R["초점 속성을<br/>LLM으로 재해석"]
    A -->|confirm| C["초점 속성 재질문"]
    A -->|recommend| END1(["추천 → 종료 보상"])
    A -->|handoff| END2(["상담원 이관 → 종료"])
    Q --> S
    R --> S
    C --> S
```

- **보상**: 종료 시 `(TP − λ_fp·FP − λ_fn·FN) / max(1, |자격 서비스|)`. λ_fp=1, λ_fn=2(놓친 지원의 손실을 더 크게 봄). 행동마다 비용(질문 0.02, 재확인 0.04, 소형 0.01, 중형 0.05), 이관 비용 1.5
- **추천 결정 규칙** (모든 정책 공통): 규칙을 3값 논리(참/거짓/모름)로 평가하고, 모름이면 train 기저율을 써서 p > λ_fp/(1+λ_fp+λ_fn)인 서비스를 추천
- **초점 속성**: 이미 물은 속성 중 (미결정 서비스 의존도) × (해석 불확실성)이 가장 큰 것
- **학습**: Double + Dueling DQN, invalid action masking, n-step(3) return, val 기준 조기 종료

### 2-3. 하네스: 가드레일 soft → hard

새 검사는 **soft(경고만)**로 시작한다. 경고를 검토해 기준이나 데이터를 고치고, **경고가 0건으로 유지되면 hard(위반 시 실패)로 승격**한다. 이력은 `configs/guardrails.yaml`의 `history`에 남긴다.

```mermaid
stateDiagram-v2
    direction LR
    state "검토" as review
    [*] --> soft: 새 검사
    soft --> review: 경고 발생
    review --> soft: 오탐이면 검사 수정 / 실제 문제면 데이터·기준 수정
    soft --> hard: 경고 0건 유지
    hard --> [*]
```

| 단계 | 대표 검사 | 승격 사례 |
|---|---|---|
| rules | 원문 인용 일치, 임계값 근거, 구간 경계 정렬, 관측 가능 속성 | 첫 빌드 경고 64건(오탐 0) → 근거 메모 추가·구간 경계 갱신(2026 생계급여 30% → **32%**) → 5개 승격 |
| answers | 자리표시자 개수, 단위 중복, 한글 비율 | 한글 비율 오탐 32건 수정 후 승격. 단위 중복 43건은 버리지 않고 **결정적 수리 단계** 추가 |
| parses | JSON 형식, 값 범위 | 위반 출력은 버리고 판단 불가로 처리 (시스템 fallback) |
| agent | 마스킹 위반, 턴 상한, 근거 없는 추천 | soft 감시가 평면 DQN의 병적 행동을 먼저 드러냄 |
| 실험 | test 1회 평가 | 잠금 파일로 강제 (hard) |

테스트 91개. 하네스가 잡은 버그: 월소득 0원 파싱 실패, float 격자 렌더러 오류, 이관 때문에 F1이 부풀려지는 착시, 학습 때 잠근 이관이 평가에서 열림, 파이프라인 종료 코드 은폐, LLM 해석기 프롬프트의 기준 연도 누락, 정답이 모순인 생성 문장.

---

## 3. 결과

결론은 **사전에 적힌 기준을 코드가 기계적으로 적용한 판정**만 쓴다.

```bash
uv run python -m welfare_rl.eval.verdict   # configs/hypotheses.yaml → docs/verdict.md (자동 생성)
```

- 가설·기준: [configs/hypotheses.yaml](configs/hypotheses.yaml) — 계획서 v3(2026-10-31)와 결과 이전 코드에서 문구 그대로 옮김. 사전에 수치가 없던 기준은 새로 만들지 않고 "기준 없음"으로 둔다.
- 판정: [docs/verdict.md](docs/verdict.md) — 자동 생성, 직접 수정하지 않음
- 결정 이력: [docs/decision_log.md](docs/decision_log.md) — 결정마다 근거 데이터(train/val/test)와 결과 전후를 기록
- 통계: 가구 단위 쌍체 bootstrap (B=5000, RL은 가구별 5 seed 평균), 다중비교는 Holm
- RL 대표 변형은 **val만으로** 선택: `macro_dqn_nohandoff` (seed별 val 최고 보상 평균 −0.308 vs 이관 허용 −0.491)

### 3-0. 현재 결론 (2026-11-28 사후 분석 반영)

1. **RL은 사전에 지정한 규칙 baseline들을 이겼다.** test를 같은 조건으로 재생해 답변 틀을 기록한 뒤 틀별로 보면(180,000 에피소드 전부 잠긴 로그와 일치), 임계값 cascade·VoI·중형 고정 모두에 대해 **판정 대상 19개 틀 전부에서 RL이 높았다** (vs 임계값 cascade 차이 범위 +0.12 ~ +1.04). → [docs/template_analysis_test.md](docs/template_analysis_test.md)
2. **그러나 튜닝한 단순 규칙이 RL을 이겼다 (val).** train에서 격자 탐색(72개 설정)으로 고른 규칙 — 규칙 해석기만 쓰고, 못 읽으면 다시 묻고, LLM 해석기는 쓰지 않는다 — 이 val에서 −0.189로 RL(−0.349)보다 높았다. 17개 틀 중 RL 우세 1, 동률 2, 열세 14. 사전에 정한 문구 규칙에 따른 판정은 **"튜닝한 규칙과 차이 없음. 이 설정에서는 RL까지 필요하지 않다"**. 튜닝은 train에서, 보고는 val에서 했다(체크포인트 선택에 쓴 가구 제외). 이 결론의 범위는 **이 비용 설정과 이 틀 집합**이다. → [docs/cascade_tuning.md](docs/cascade_tuning.md)
3. **사전 가설 H1(같은 정확도에서 비용 절감)은 미달, go/no-go 2는 미달인데도 진행했다** (아래 3-1, 3-3).

해석
- 사전에 지정한 baseline이 약했다. LLM 해석기를 쓰는 cascade는 격자 전체에서 나빴다(train −0.86 ~ −1.03, 다시 묻기만 하는 설정은 −0.33). LLM 해석기가 애매한 답을 확신하고 틀리게 읽기 때문이다.
- 환경의 비용 설정이 문제를 쉽게 만들었다. 재확인 비용(0.04)이 중형 LLM 비용(0.05)보다 싸고, 재확인하면 분명한 답이 나올 확률이 높다.
- DQN은 자기 행동 공간에 있는 더 좋은 정책(다시 묻기 위주)을 찾지 못했다.
- 불확실성의 단위는 가구가 아니라 답변 틀이다(val·test에 속성당 2~10개). 그래서 "+0.289 [+0.250, +0.331]"은 주 수치로 쓰지 않고 틀별 범위로 보고한다. 규칙은 [configs/posthoc.yaml](configs/posthoc.yaml)에 결과 전에 고정했다.
- test에 올린 RL 구성은 3개(매크로 이관 금지·이관 허용 각 5 seed, 평면 1개)였고, 튜닝한 규칙은 test에 올리지 않았다.

### 3-1. 판정 요약

| ID | 사전 등록 가설·기준 | 판정 | 수치 |
|---|---|---|---|
| GNG1 | 1인당 자격 서비스 수 평균 2~10 | **통과** | 평균 3.36 |
| GNG2 | 해석기 정확도 차이: 중형−규칙 ≥ 0.15, 중형−소형 ≥ 0.05 | **미달** | +0.107, +0.344 |
| S1 | Q-learning이 DP 최적값에 수렴 | **기준 없음** | DP 대비 갭 2.2% |
| H1 | RL이 VoI·임계값 라우팅보다 **같은 F1에서 비용을 δ 이상** 줄인다 | **미달** | RL 비용 0.070 > 비교군 0.059·0.060 (δ와 무관하게 미달) |
| P1 | test 보상, 사전 지정 비교군(greedy_medium) 대비 쌍체 우위 | **통과** | +0.666 [+0.619, +0.714], p < 0.001 |
| P2 | test 보상, 비학습 baseline 5종 모두 대비 쌍체 우위 (Holm) | **통과** | 최소 차이: vs threshold +0.289 [+0.250, +0.331] |
| H2 | 노이즈 없음·균일 비용에서 질문 정책 ≈ greedy | **판정 불가 (설계 이탈)** | DP vs 1-step greedy 상대 갭 1.4×10⁻⁵ |
| H3 | MCTS 대비 상각 | **미실행** | — |

프로토콜: test 1회 평가 **준수**(잠금 파일), test 1만 가구 **준수**, seed 10개 **미달**(5개), 사람 작성 test 세트 **미실행**.

### 3-2. 확증 결과와 탐색 결과의 구분

| 구분 | 무엇이 해당하나 |
|---|---|
| **확증** (사전 기준 + test 1회) | P1. 단, 비교군을 고정한 코드와 test 잠금의 파일 시각이 같은 분이라 선후는 세션 기록에만 근거 |
| **사전 기준 있음, 결과 미달** | GNG2, H1 |
| **탐색** (val 기반 또는 test 이후 추가) | P2(test 이후 추가), threshold 대비 +0.289를 주 결과로 삼는 것, 매크로 행동 공간·이관 비용 선택, 모든 sweep |
| **결론에 쓰지 않음** | 답변 라벨 골든셋 LLM 초안 (`golden/llm_draft_labels.yaml`) — 맹검 2인 판정 전 |

### 3-3. 사전 규칙 위반

- **GNG2 미달 시 사전 규칙은 A'안 전환이었으나 전환하지 않고 진행했다.** 이후의 모든 결과는 이 이탈 위에서 얻어졌다.
- 해석기 측정 방식(프롬프트·렌더러)은 1차 GNG2 미달 결과를 본 뒤 바꿨다. 바꾼 뒤에도 미달이다.

### 3-4. test 수치 (참고용 전체 표)

| 정책 | 보상 | F1 | 정밀도 | 해석 비용 | 질문 수 |
|---|---|---|---|---|---|
| 오라클 (상한) | +0.561 | 1.000 | 1.000 | 0 | 12.0 |
| 매크로 DQN (이관 금지, 5 seed) | −0.279 ± 0.025 | 0.790 | 0.823 | 0.070 | 8.2 |
| 매크로 DQN (이관 허용, 5 seed) | −0.476 ± 0.079 | — | — | 0.040 | 5.7 |
| 임계값 cascade | −0.569 | 0.750 | 0.670 | 0.060 | 7.8 |
| VoI 휴리스틱 | −0.572 | 0.749 | — | 0.059 | 7.8 |
| 항상 이관 | −0.819 | — | — | 0 | 0 |
| greedy | −0.821 | 0.619 | — | 0 | 9.3 |
| 모두 질문 | −0.898 | 0.619 | — | 0 | 12.0 |
| 중형 고정 | −0.945 | 0.728 | — | 0.308 | 8.2 |
| 평면 DQN (ablation) | −1.101 | — | — | 0.225 | 11.9 |

이관을 쓰는 정책의 F1은 이관 에피소드를 정답으로 세므로 비교에 쓰지 않는다.

### 3-5. 답변 라벨 골든셋 (진행 중)

라벨이 문장과 맞는지는 **맹검 2인 판정**으로 측정한다. 규칙은 판정 전에 [golden/protocol.yaml](golden/protocol.yaml)에 고정했다.

1. `golden/blind_sheet_A.csv`, `golden/blind_sheet_B.csv`를 서로 다른 두 사람이 [판정 지침](golden/annotation_guide.md)에 따라 채운다 (168문항, 라벨·유형 숨김, 순서 다름). 판정자에게 `golden/answer_key_DO_NOT_SHARE.csv`를 보여주지 않는다.
2. 채운 시트를 `golden/filled/`에 넣고 `uv run python -m welfare_rl.eval.golden`을 실행한다.
3. **κ ≥ 0.6일 때만** 결과를 결론에 쓴다. 불일치 문항은 `blind_sheet_C.csv`로 제3 판정자가 결정한다.

### 3-6. 한계

- 소득·점유 형태·자녀 나이는 공식 통계로 보정한 **합성 변수**다.
- 규칙은 34개이고 재산·장애 등 관측할 수 없는 조건은 제외했다. 정답은 "공식 선정기준을 근사한 규칙"이다.
- 답변은 LLM이 생성했다. 라벨 유효율은 골든셋 판정 전이라 미측정이다.
- RL의 기여는 해석기 라우팅·재확인·멈춤이다. 질문 순서는 휴리스틱이 정한다.
- 사전 등록 문서와 판정 기준 코드는 git에 커밋되지 않아, 작성 시점의 증거가 파일 시스템 시각뿐이다.

### 3-7. 탐색 결과: 보상 설정 sweep (val 2,000가구 — 확증 아님)

test가 잠겨 있어 val에서만 평가했다. 원자료 `runs/eval/sweep_val.json`, `runs/eval/sweep_val_lambda.json`.

**놓친 지원의 벌점 λ_fn (이관 금지, RL 1 seed)**

| λ_fn | RL 보상 | 같은 설정의 최강 baseline | RL 재현율 | RL 정밀도 | 임계값 baseline 재현율 |
|---|---|---|---|---|---|
| 1 | −0.133 | −0.664 (중형 고정) | 0.724 | 0.867 | 0.885 |
| 2 | −0.349 | −0.790 (중형 고정) | 0.763 | 0.834 | 0.885 |
| 4 | −0.672 | −1.085 (임계값) | 0.842 | 0.748 | 0.885 |

관찰: λ_fn이 커질수록 RL의 재현율은 오르고 정밀도는 내린다. 임계값 baseline의 재현율은 설정과 무관하게 같다.

**이관 비용 h (이관 허용, RL 3 seed)**

| h | RL 보상 | RL 이관률 | 항상 이관 |
|---|---|---|---|
| 1.0 | −0.324 | 100% | −0.324 |
| 1.5 | −0.511 | 47.6% | −0.824 |
| 2.0 | −0.525 | 25.8% | −1.324 |

관찰: h=1.0에서 RL은 3 seed 모두 "항상 이관"으로 수렴했다(학습이 자명해지는 구간). h가 커질수록 이관률이 줄어든다.

### 3-8. RL이 배운 것: 답변 유형별 행동 (val 2,000가구 — 탐색)

`uv run python -m welfare_rl.eval.behavior` → `runs/eval/behavior_val.json`, `docs/figures/behavior.png`.
답변 유형은 정책에게 보이지 않는다. 정책은 해석기 간 불일치·판단 불가 신호만 본다.

| 답변 유형 | RL 재확인 비율 (5 seed) | 임계값 cascade 재확인 비율 | RL 중형 재해석 비율 |
|---|---|---|---|
| 분명함 (clean) | 0.13 | 0.00 | 0.24 |
| 해석 어려움 (hard) | 0.38 | 0.07 | 0.22 |
| 애매함 (vague) | 0.43 | 0.18 | 0.24 |
| 회피·엉뚱함 (off) | 0.46 | 0.44 | 0.21 |

| | RL | 임계값 cascade | 중형 고정 |
|---|---|---|---|
| 에피소드당 질문 수 | 8.44 | 8.26 | 8.05 |
| 추천 시점의 미결정 서비스 수 | 3.10 | 0.01 | 2.38 |

관찰
- RL의 재확인 비율은 분명한 답변(0.13)보다 문제 있는 답변(0.38~0.46)에서 3배 안팎 높다.
- RL의 중형 재해석 비율은 답변 유형과 무관하게 0.21~0.24로 비슷하다.
- RL은 미결정 서비스가 평균 3.1개 남은 상태에서 추천하고 멈춘다 (임계값 cascade는 0.01개).

---

## 4. 저장소 구조

```
configs/
  attributes.yaml        속성 스키마 (질문 가능 여부, 판정 구간)
  augment_priors.yaml    가구 보강 분포 + 공식 통계 보정 목표
  services_rules.yaml    서비스 자격 규칙 원본 (사람 검수, 원문 인용)
  guardrails.yaml        가드레일 모드와 승격 이력
src/welfare_rl/
  data/                  수집·분류·보강·보정·분할
  rules/                 규칙 DSL·평가기·빌드
  answers/               답변 사양·생성·코퍼스
  parsers/               규칙 해석기·LLM 해석기·평가
  env/                   MDP 환경
  agents/                baseline · DQN · 매크로 행동 · S1 축소판 DP
  eval/                  평가 러너 · test 최종 평가 · 판정 · 골든셋 채점 · 그림
  guardrails/            가드레일 공통 틀
  pipeline.py            하네스 러너
docs/plan.md             계획 (v3)
docs/results.md          상세 결과
docs/verdict.md          사전 기준 판정 (자동 생성)
docs/decision_log.md     의사결정 로그
golden/                  골든셋 프로토콜·판정 시트·지침
runs/                    실행 기록·체크포인트·평가 결과 (git 미추적)
data/                    수집·생성 데이터 (git 미추적, services.jsonl만 추적)
```
