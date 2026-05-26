# 범용 키보드/마우스 매크로

Windows용 Python 매크로 프로그램입니다. 마우스·키보드 입력을 녹화하고, 트리거 키로 1회/홀드/토글 모드로 재생합니다.

## 기능

- 마우스 이동·클릭·스크롤, 키보드 입력 녹화
- 마우스 이동 기록 on/off (클릭·키만 기록 가능)
- 동작 목록 실시간 표시, 지연 일괄 수정
- 트리거 키/마우스 버튼 지정
- 실행 모드: 1회 / 홀드 반복 / 토글 반복
- JSON 저장·불러오기

## 설치 및 실행

```powershell
git clone https://github.com/YOUR_USERNAME/universal-macro.git
cd universal-macro
pip install -r requirements.txt
python main.py
```

## 요구 사항

- Windows 10 이상
- Python 3.10+

## GitHub Actions

`main` 브랜치에 push하면 자동으로 문법 검사가 실행됩니다.
