# GitHub 업로드 (1회만)

로컬 Git 저장소와 Actions 설정은 완료되었습니다. 아래만 실행하면 웹에서 자동 검사(CI)가 동작합니다.

## 1. GitHub 로그인

```powershell
gh auth login
```

브라우저에서 GitHub 계정으로 인증합니다.

## 2. 저장소 생성 및 업로드

```powershell
cd c:\Users\KIM\Desktop\Cursor\macro
gh repo create universal-macro --public --source=. --remote=origin --push --description "Windows keyboard/mouse macro (Python)"
```

완료 후 표시되는 주소가 저장소 URL입니다.

예시: `https://github.com/내아이디/universal-macro`

## 3. 자동 실행 (Actions)

- `main` 브랜치에 push할 때마다 Windows에서 문법 검사가 자동 실행됩니다.
- GitHub 웹 → **Actions** 탭에서 결과를 확인할 수 있습니다.

## 수동으로 만들 경우

1. https://github.com/new 에서 저장소 이름 `universal-macro` 생성
2. 아래 실행:

```powershell
cd c:\Users\KIM\Desktop\Cursor\macro
git remote add origin https://github.com/내아이디/universal-macro.git
git push -u origin main
```

`README.md`의 `YOUR_USERNAME`을 본인 GitHub 아이디로 바꿔 주세요.
