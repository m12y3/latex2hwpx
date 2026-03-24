# latex2hwpx

LaTeX / Markdown 문서를 한컴오피스 한글(HWPX) 형식으로 변환하는 Python 스크립트입니다.

## 특징

- **외부 의존성 없음** - Python 표준 라이브러리만 사용
- **수식을 네이티브 한글 수식 객체로 변환** - 한글 수식 편집기에서 더블클릭하여 편집 가능
- **LaTeX + Markdown 혼합 문서 지원**

## 지원하는 요소

| 요소 | LaTeX | Markdown |
|------|-------|----------|
| 제목 | `\title{}`, `\section{}` | `# ## ###` |
| 볼드 | `\textbf{}` | `**텍스트**` |
| 이탤릭 | `\textit{}`, `\emph{}` | `*텍스트*` |
| 밑줄 | `\underline{}` | - |
| 인라인 수식 | `$...$`, `\(...\)` | `$...$` |
| 디스플레이 수식 | `$$...$$`, `\[...\]`, `equation`, `align` | `$$...$$` |
| 목록 | `itemize`, `enumerate` | `- item`, `1. item` |
| 특수문자 | `\&`, `\%`, `---` 등 | - |

### 수식 변환 (LaTeX → HwpEqn)

| LaTeX | HwpEqn |
|-------|--------|
| `\frac{a}{b}` | `{a} OVER {b}` |
| `\sqrt{x}` | `SQRT {x}` |
| `\sum`, `\int`, `\prod` | `SUM`, `INT`, `PROD` |
| `\left( \right)` | `LEFT ( RIGHT )` |
| `\cdot`, `\times` | `CDOT`, `TIMES` |
| `\alpha`, `\beta`, ... | `alpha`, `beta`, ... |
| `\Longleftrightarrow` | `DLLARROW` |
| `\Rightarrow` | `DARROW` |

## 사용법

```bash
py latex2hwpx.py input.tex                # → input.hwpx 생성
py latex2hwpx.py input.tex output.hwpx    # 출력 파일명 지정
py latex2hwpx.py document.md              # Markdown 파일도 지원
```

첫 실행 시 `Skeleton.hwpx` 템플릿이 필요합니다 (같은 디렉토리에 포함되어 있거나, 없으면 자동 다운로드).

## 요구사항

- Python 3.10+
- 외부 패키지 불필요

## 동작 원리

1. LaTeX/Markdown 파일을 파싱하여 AST(추상 구문 트리) 생성
2. 수식을 한글 수식 편집기 스크립트(HwpEqn) 형식으로 변환
3. [python-hwpx](https://github.com/airmang/python-hwpx) 프로젝트의 `Skeleton.hwpx` 템플릿을 기반으로 `section0.xml`을 교체
4. HWPX(ZIP) 파일로 패키징

## 라이선스

MIT License
