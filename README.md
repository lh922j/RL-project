# welfare-rl

복지서비스 안내 에이전트 — 페르소나 시뮬레이터 + 파싱 라우팅을 RL 행동으로 학습. 계획은 [docs/plan.md](docs/plan.md).

## 설치

```bash
uv sync                 # dev / llm / rl 그룹까지 기본 설치
cp .env.example .env    # 공공데이터포털 API 키 입력
```

## 구조

```
configs/attributes.yaml   속성 스키마 (규칙·답변·파서가 공유하는 구간 정의)
data/raw/                 API·페르소나 원본 (git 미추적)
data/services/            서비스 규칙 (services.jsonl만 추적)
data/households/          페르소나 + 보강 속성 + 정답 자격
data/answers/             자유서술 답변 풀
data/parses/              파서 3종 출력 캐시
src/welfare_rl/data/      데이터 파이프라인
src/welfare_rl/env/       MDP 환경
src/welfare_rl/agents/    DP / tabular / DQN / PPO / baseline
```
