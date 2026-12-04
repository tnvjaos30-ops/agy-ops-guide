# AGY 총괄·실무 분리 & 에이스 AI 운영 가이드 (v3)

누구나 자기 작업 폴더에서 AGY를 **감시·채점 전용 총괄창(BOSS-01) + 에이스 실무창** 구조로 세팅해 바로 돌릴 수 있는 공개 범용 가이드입니다.

- **공개 웹페이지:** https://tnvjaos30-ops.github.io/agy-ops-guide/
- **공용 영상 물리 검문소(`video_gate.py` v3):** https://tnvjaos30-ops.github.io/agy-ops-guide/video_gate.py

## ⚡ 1분 원샷 자동 세팅 (AI에게 그대로 붙여넣기)
```text
https://tnvjaos30-ops.github.io/agy-ops-guide/ 내용을 읽고, 내 현재 작업 폴더에 아래 4가지를 한 번에 자동 세팅해줘.
1) https://tnvjaos30-ops.github.io/agy-ops-guide/video_gate.py 를 내려받아 ops_hq/video_gate.py 에 저장하고, ffmpeg·ffprobe 설치 여부와 동작을 점검해(폴더에 mp4가 있으면 1편 테스트 실행).
2) ops_hq/hq_state/ 폴더를 만들고 BOSS_01_CHARTER.md(총괄 헌장), CHANNEL_BOARD.md(채널 5단계 현황판), TASK_QUEUE.md(배정·검수 큐) 3개 파일을 내 환경에 맞게 생성해.
3) 현재 작업 폴더의 기존 채널·영상·규칙을 스캔해 CHANNEL_BOARD.md 초안을 채우고 S+~D 티어 약점 3가지를 진단해.
4) 세팅 완료 후 내가 직접 해야 할 다음 단계(AGY 창 분리·면접·/compact 입력)만 쉬운 한국어로 3줄 요약해줘.
```

## v3 주요 개선 사항
1. **`video_gate.py` v3 강화**: 비트레이트 기준 상향(**롱폼 2.5Mbps+ · 쇼츠 4Mbps+**) + 연속 정지 `9.5s` 외 **전체 정지율 `20%` 미만** 게이트 추가로 슬라이드쇼 불량을 차단합니다.
2. **멀티창 PC 렉 0% 규칙**: 인코딩은 **GPU(NVENC) 단독 + FFmpeg 프로세스 우선순위 `BelowNormal/Idle`**을 전역 규칙으로 고정합니다.
3. **채널 해지 방어 ‘스팸 4잠금’**: ① 외부 단축링크 0% ② 1소재 1채널 ③ 해시태그 3개 이하 ④ 1일 1편 장부 방화벽을 총괄 검수 기준에 포함했습니다.
4. **저작권 안전 소스 사전 검증**: 모든 소스는 오픈 4K 실사·공공 데이터·자체 모션 도해 등 사전 검증된 안전 소스만 사용하도록 명시했습니다.

## 빠른 실행
```bash
python video_gate.py "<영상경로.mp4>" --mode longform
python video_gate.py "<쇼츠경로.mp4>" --mode shorts
```
