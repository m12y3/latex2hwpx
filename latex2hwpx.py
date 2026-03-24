#!/usr/bin/env python3
"""latex2hwpx.py - LaTeX 문서를 HWPX (한컴오피스 한글) 형식으로 변환합니다.

Usage:
    py latex2hwpx.py input.tex [output.hwpx]

Skeleton.hwpx 템플릿(python-hwpx 프로젝트 제공)을 기반으로
section0.xml을 LaTeX 내용으로 교체하여 HWPX 파일을 생성합니다.

지원하는 LaTeX 요소:
    - 문서 구조: \\title, \\author, \\date, \\maketitle
    - 섹션: \\section, \\subsection, \\subsubsection
    - 텍스트 서식: \\textbf, \\textit, \\underline, \\emph
    - 수식: $...$, $$...$$, \\(...\\), \\[...\\], equation/align 환경
    - 목록: itemize, enumerate 환경
    - 줄바꿈: \\\\, \\newline
    - 특수문자: \\&, \\%, \\$, \\#, \\_, \\{, \\}
"""

import sys
import os
import re
import zipfile
import urllib.request
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Optional


# ============================================================
# Skeleton.hwpx 템플릿 관리
# ============================================================

SKELETON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'Skeleton.hwpx')
SKELETON_URL = ('https://github.com/airmang/python-hwpx/raw/main/'
                'examples/Skeleton.hwpx')


def ensure_skeleton():
    """Skeleton.hwpx 템플릿이 있는지 확인하고, 없으면 다운로드합니다."""
    if os.path.isfile(SKELETON_PATH):
        return
    print(f"템플릿 다운로드 중: {SKELETON_URL}")
    urllib.request.urlretrieve(SKELETON_URL, SKELETON_PATH)
    print(f"템플릿 저장: {SKELETON_PATH}")


# ============================================================
# OWPML 네임스페이스 (Skeleton.hwpx와 동일하게 유지)
# ============================================================

NS = {
    'ha':  'http://www.hancom.co.kr/hwpml/2011/app',
    'hp':  'http://www.hancom.co.kr/hwpml/2011/paragraph',
    'hp10': 'http://www.hancom.co.kr/hwpml/2016/paragraph',
    'hs':  'http://www.hancom.co.kr/hwpml/2011/section',
    'hc':  'http://www.hancom.co.kr/hwpml/2011/core',
    'hh':  'http://www.hancom.co.kr/hwpml/2011/head',
    'hhs': 'http://www.hancom.co.kr/hwpml/2011/history',
    'hm':  'http://www.hancom.co.kr/hwpml/2011/master-page',
    'hpf': 'http://www.hancom.co.kr/schema/2011/hpf',
    'dc':  'http://purl.org/dc/elements/1.1/',
    'opf': 'http://www.idpf.org/2007/opf/',
    'ooxmlchart': 'http://www.hancom.co.kr/hwpml/2016/ooxmlchart',
    'epub': 'http://www.idpf.org/2007/ops',
    'config': 'urn:oasis:names:tc:opendocument:xmlns:config:1.0',
}

# 네임스페이스 선언 문자열 (section0.xml 루트에 삽입)
NS_DECLS = ' '.join(f'xmlns:{k}="{v}"' for k, v in NS.items())


# ============================================================
# LaTeX AST 노드 정의
# ============================================================

class NodeType(Enum):
    DOCUMENT = auto()
    TITLE = auto()
    AUTHOR = auto()
    DATE = auto()
    MAKETITLE = auto()
    SECTION = auto()
    SUBSECTION = auto()
    SUBSUBSECTION = auto()
    PARAGRAPH = auto()
    TEXT = auto()
    BOLD = auto()
    ITALIC = auto()
    UNDERLINE = auto()
    MATH_INLINE = auto()
    MATH_DISPLAY = auto()
    ITEMIZE = auto()
    ENUMERATE = auto()
    ITEM = auto()
    NEWLINE = auto()


@dataclass
class Node:
    type: NodeType
    content: str = ""
    children: list = field(default_factory=list)


# ============================================================
# LaTeX 파서
# ============================================================

class LaTeXParser:
    SPECIAL_CHARS = {
        r'\&': '&', r'\%': '%', r'\$': '$', r'\#': '#',
        r'\_': '_', r'\{': '{', r'\}': '}', r'\~': '~',
        '``': '\u201c', "''": '\u201d',
        '~': '\u00a0',
        '---': '\u2014', '--': '\u2013',
    }

    def __init__(self, text: str):
        self.text = text

    def _is_markdown(self) -> bool:
        """마크다운 형식인지 감지합니다."""
        indicators = [r'^#{1,3}\s', r'^\*\*', r'^---\s*$', r'^>\s',
                      r'^- ']
        for pat in indicators:
            if re.search(pat, self.text, re.MULTILINE):
                return True
        return False

    def parse(self) -> Node:
        doc = Node(NodeType.DOCUMENT)
        body_match = re.search(
            r'\\begin\{document\}(.*?)\\end\{document\}',
            self.text, re.DOTALL
        )

        if body_match:
            # 순수 LaTeX
            preamble = self.text[:body_match.start()]
            for cmd, ntype in [('title', NodeType.TITLE),
                               ('author', NodeType.AUTHOR),
                               ('date', NodeType.DATE)]:
                val = self._extract_command(preamble, cmd)
                if val:
                    doc.children.append(Node(ntype, content=val))
            body = body_match.group(1)
            doc.children.extend(self._parse_body(body))
        elif self._is_markdown():
            # 마크다운 + LaTeX 수식 혼합
            doc.children.extend(self._parse_markdown(self.text))
        else:
            # LaTeX 본문만 (document 환경 없음)
            doc.children.extend(self._parse_body(self.text))
        return doc

    def _extract_command(self, text, cmd):
        m = re.search(rf'\\{cmd}\{{([^}}]*)\}}', text)
        return m.group(1) if m else None

    def _parse_body(self, text):
        nodes = []
        text = re.sub(r'(?<!\\)%.*$', '', text, flags=re.MULTILINE)
        i = 0
        current_text = []

        def flush_text():
            nonlocal current_text
            t = ''.join(current_text).strip()
            if t:
                for p in re.split(r'\n\s*\n', t):
                    p = p.strip()
                    if p:
                        para = Node(NodeType.PARAGRAPH)
                        para.children = self._parse_inline(p)
                        nodes.append(para)
            current_text = []

        while i < len(text):
            if text[i:].startswith('\\maketitle'):
                flush_text()
                nodes.append(Node(NodeType.MAKETITLE))
                i += len('\\maketitle')
                continue

            sec_match = re.match(
                r'\\(subsubsection|subsection|section)\*?\{([^}]*)\}',
                text[i:]
            )
            if sec_match:
                flush_text()
                sec_type = {'section': NodeType.SECTION,
                            'subsection': NodeType.SUBSECTION,
                            'subsubsection': NodeType.SUBSUBSECTION
                            }[sec_match.group(1)]
                nodes.append(Node(sec_type, content=sec_match.group(2)))
                i += sec_match.end()
                continue

            env_match = re.match(
                r'\\begin\{(itemize|enumerate)\}', text[i:]
            )
            if env_match:
                flush_text()
                env_name = env_match.group(1)
                env_type = (NodeType.ITEMIZE if env_name == 'itemize'
                            else NodeType.ENUMERATE)
                end_m = re.search(rf'\\end\{{{env_name}\}}',
                                  text[i + env_match.end():])
                if end_m:
                    env_body = text[i + env_match.end():
                                    i + env_match.end() + end_m.start()]
                    env_node = Node(env_type)
                    env_node.children = self._parse_items(env_body)
                    nodes.append(env_node)
                    i += env_match.end() + end_m.end()
                else:
                    i += env_match.end()
                continue

            eq_match = re.match(
                r'\\begin\{(equation\*?|align\*?|gather\*?)\}'
                r'(.*?)\\end\{\1\}',
                text[i:], re.DOTALL
            )
            if eq_match:
                flush_text()
                nodes.append(Node(NodeType.MATH_DISPLAY,
                                  content=eq_match.group(2).strip()))
                i += eq_match.end()
                continue

            current_text.append(text[i])
            i += 1

        flush_text()
        return nodes

    def _parse_markdown(self, text: str) -> list:
        """마크다운 + LaTeX 수식 혼합 문서를 파싱합니다."""
        nodes = []
        lines = text.split('\n')
        i = 0
        list_items = []
        list_type = None

        def flush_list():
            nonlocal list_items, list_type
            if list_items:
                lt = NodeType.ENUMERATE if list_type == 'ol' else NodeType.ITEMIZE
                list_node = Node(lt)
                list_node.children = list_items
                nodes.append(list_node)
                list_items = []
                list_type = None

        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            # 빈 줄
            if not stripped:
                flush_list()
                i += 1
                continue

            # 수평선 ---
            if re.match(r'^---+\s*$', stripped):
                flush_list()
                i += 1
                continue

            # 제목: # ## ###
            hm = re.match(r'^(#{1,3})\s+(.+)$', stripped)
            if hm:
                flush_list()
                level = len(hm.group(1))
                sec_type = {1: NodeType.SECTION,
                            2: NodeType.SUBSECTION,
                            3: NodeType.SUBSUBSECTION}[level]
                nodes.append(Node(sec_type, content=hm.group(2)))
                i += 1
                continue

            # 디스플레이 수식 $$...$$  (한 줄 또는 여러 줄)
            if stripped.startswith('$$'):
                flush_list()
                # 같은 줄에 닫는 $$ 있는지
                if stripped.endswith('$$') and len(stripped) > 4:
                    eq_content = stripped[2:-2].strip()
                    nodes.append(Node(NodeType.MATH_DISPLAY,
                                      content=eq_content))
                    i += 1
                else:
                    # 여러 줄 수식
                    eq_lines = [stripped[2:]]
                    i += 1
                    while i < len(lines):
                        if lines[i].strip().endswith('$$'):
                            eq_lines.append(
                                lines[i].strip().rstrip('$').strip())
                            i += 1
                            break
                        eq_lines.append(lines[i])
                        i += 1
                    eq_content = '\n'.join(eq_lines).strip()
                    nodes.append(Node(NodeType.MATH_DISPLAY,
                                      content=eq_content))
                continue

            # 인용 >
            if stripped.startswith('>'):
                flush_list()
                content = stripped.lstrip('>').strip()
                para = Node(NodeType.PARAGRAPH)
                para.children = self._parse_md_inline(content)
                nodes.append(para)
                i += 1
                continue

            # 목록 - item
            md_list = re.match(r'^[-*]\s+(.+)$', stripped)
            if md_list:
                if list_type != 'ul':
                    flush_list()
                    list_type = 'ul'
                item = Node(NodeType.ITEM)
                item.children = self._parse_md_inline(md_list.group(1))
                list_items.append(item)
                i += 1
                continue

            # 번호 목록 1. item
            md_olist = re.match(r'^\d+[.)]\s+(.+)$', stripped)
            if md_olist:
                if list_type != 'ol':
                    flush_list()
                    list_type = 'ol'
                item = Node(NodeType.ITEM)
                item.children = self._parse_md_inline(md_olist.group(1))
                list_items.append(item)
                i += 1
                continue

            # 일반 텍스트 (연속된 줄을 하나의 문단으로)
            flush_list()
            para_lines = [stripped]
            i += 1
            while i < len(lines):
                s = lines[i].strip()
                if (not s or s.startswith('#') or s.startswith('$$')
                        or s.startswith('---') or s.startswith('>')
                        or re.match(r'^[-*]\s+', s)
                        or re.match(r'^\d+[.)]\s+', s)):
                    break
                para_lines.append(s)
                i += 1
            para_text = ' '.join(para_lines)
            para = Node(NodeType.PARAGRAPH)
            para.children = self._parse_md_inline(para_text)
            nodes.append(para)

        flush_list()
        return nodes

    def _parse_md_inline(self, text: str) -> list:
        """마크다운 인라인 서식 + LaTeX 수식을 파싱합니다."""
        nodes = []
        i = 0

        while i < len(text):
            # 인라인 수식 $...$
            im = re.match(r'\$([^\$]+?)\$', text[i:])
            if im and text[i] == '$':
                nodes.append(Node(NodeType.MATH_INLINE,
                                  content=im.group(1).strip()))
                i += im.end()
                continue

            # 볼드 **...**
            bm = re.match(r'\*\*(.+?)\*\*', text[i:])
            if bm and text[i:i+2] == '**':
                bold = Node(NodeType.BOLD)
                bold.children = self._parse_md_inline(bm.group(1))
                nodes.append(bold)
                i += bm.end()
                continue

            # 이탤릭 *...*
            em = re.match(r'\*([^*]+?)\*', text[i:])
            if em and text[i] == '*':
                italic = Node(NodeType.ITALIC)
                italic.children = self._parse_md_inline(em.group(1))
                nodes.append(italic)
                i += em.end()
                continue

            # LaTeX 특수문자
            replaced = False
            for pat, repl in sorted(self.SPECIAL_CHARS.items(),
                                     key=lambda x: -len(x[0])):
                if text[i:].startswith(pat) and pat.startswith('\\'):
                    nodes.append(Node(NodeType.TEXT, content=repl))
                    i += len(pat)
                    replaced = True
                    break
            if replaced:
                continue

            # 일반 문자
            nodes.append(Node(NodeType.TEXT, content=text[i]))
            i += 1

        return self._merge_text_nodes(nodes)

    def _parse_items(self, text):
        items = []
        for part in re.split(r'\\item\b', text)[1:]:
            part = part.strip()
            if part:
                item = Node(NodeType.ITEM)
                item.children = self._parse_inline(part)
                items.append(item)
        return items

    def _parse_inline(self, text):
        nodes = []
        i = 0
        while i < len(text):
            dm = (re.match(r'\$\$(.+?)\$\$', text[i:], re.DOTALL) or
                  re.match(r'\\\[(.+?)\\\]', text[i:], re.DOTALL))
            if dm:
                nodes.append(Node(NodeType.MATH_DISPLAY,
                                  content=dm.group(1).strip()))
                i += dm.end()
                continue

            im = (re.match(r'\$([^\$]+?)\$', text[i:]) or
                  re.match(r'\\\((.+?)\\\)', text[i:], re.DOTALL))
            if im:
                nodes.append(Node(NodeType.MATH_INLINE,
                                  content=im.group(1).strip()))
                i += im.end()
                continue

            fmt_match = re.match(
                r'\\(textbf|textit|underline|emph)\{', text[i:]
            )
            if fmt_match:
                cmd = fmt_match.group(1)
                brace_start = i + fmt_match.end()
                content = self._extract_braced(text, brace_start - 1)
                if content is not None:
                    fmt_type = {'textbf': NodeType.BOLD,
                                'textit': NodeType.ITALIC,
                                'underline': NodeType.UNDERLINE,
                                'emph': NodeType.ITALIC}[cmd]
                    fmt_node = Node(fmt_type)
                    fmt_node.children = self._parse_inline(content)
                    nodes.append(fmt_node)
                    i = brace_start + len(content) + 1
                    continue

            nl = re.match(r'\\\\|\\newline\b', text[i:])
            if nl:
                nodes.append(Node(NodeType.NEWLINE))
                i += nl.end()
                continue

            replaced = False
            for pat, repl in sorted(self.SPECIAL_CHARS.items(),
                                     key=lambda x: -len(x[0])):
                if text[i:].startswith(pat):
                    nodes.append(Node(NodeType.TEXT, content=repl))
                    i += len(pat)
                    replaced = True
                    break
            if replaced:
                continue

            unknown_cmd = re.match(r'\\[a-zA-Z]+\*?(?:\{[^}]*\})?', text[i:])
            if unknown_cmd and text[i] == '\\':
                i += unknown_cmd.end()
                continue

            nodes.append(Node(NodeType.TEXT, content=text[i]))
            i += 1

        return self._merge_text_nodes(nodes)

    def _extract_braced(self, text, start):
        if start >= len(text) or text[start] != '{':
            return None
        depth = 0
        i = start
        while i < len(text):
            if text[i] == '{':
                depth += 1
            elif text[i] == '}':
                depth -= 1
                if depth == 0:
                    return text[start + 1:i]
            i += 1
        return None

    def _merge_text_nodes(self, nodes):
        merged = []
        for node in nodes:
            if (node.type == NodeType.TEXT and merged
                    and merged[-1].type == NodeType.TEXT):
                merged[-1].content += node.content
            else:
                merged.append(node)
        for node in merged:
            if node.type == NodeType.TEXT:
                node.content = re.sub(r'\s+', ' ', node.content)
        return merged


# ============================================================
# XML 빌더 (문자열 기반 - 네임스페이스 정확히 제어하기 위함)
# ============================================================

def _esc(text: str) -> str:
    """XML 특수문자 이스케이프"""
    return (text.replace('&', '&amp;').replace('<', '&lt;')
            .replace('>', '&gt;').replace('"', '&quot;'))


def _find_brace_content(text: str, start: int) -> tuple[str, int] | None:
    """text[start]가 '{'인 경우, 대응하는 '}'까지의 내용과 끝 위치를 반환합니다.
    중첩 중괄호를 올바르게 처리합니다."""
    if start >= len(text) or text[start] != '{':
        return None
    depth = 0
    i = start
    while i < len(text):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start + 1:i], i + 1
        i += 1
    return None


def _replace_frac(eq: str) -> str:
    r"""\\frac{...}{...} → {...} OVER {...} (중첩 중괄호 지원)"""
    result = []
    i = 0
    while i < len(eq):
        if eq[i:].startswith('\\frac'):
            pos = i + 5  # skip \frac
            # 첫 번째 중괄호 (분자)
            num = _find_brace_content(eq, pos)
            if num:
                num_content, pos = num
                # 두 번째 중괄호 (분모)
                den = _find_brace_content(eq, pos)
                if den:
                    den_content, pos = den
                    result.append(f'{{{num_content}}} OVER {{{den_content}}}')
                    i = pos
                    continue
        result.append(eq[i])
        i += 1
    return ''.join(result)


def _replace_sqrt(eq: str) -> str:
    r"""\\sqrt{...} → SQRT {...}, \\sqrt[n]{...} → n ROOT {...}"""
    result = []
    i = 0
    while i < len(eq):
        if eq[i:].startswith('\\sqrt'):
            pos = i + 5
            # \sqrt[n]{x} 형태 체크
            if pos < len(eq) and eq[pos] == '[':
                end_bracket = eq.find(']', pos)
                if end_bracket != -1:
                    n = eq[pos + 1:end_bracket]
                    body = _find_brace_content(eq, end_bracket + 1)
                    if body:
                        content, pos = body
                        result.append(f'{n} ROOT {{{content}}}')
                        i = pos
                        continue
            # \sqrt{x} 형태
            body = _find_brace_content(eq, pos)
            if body:
                content, pos = body
                result.append(f'SQRT {{{content}}}')
                i = pos
                continue
        result.append(eq[i])
        i += 1
    return ''.join(result)


def _latex_to_hwpeqn(latex: str) -> str:
    """LaTeX 수식을 한글 수식 편집기(HwpEqn) 스크립트로 변환합니다.

    HwpEqn 주요 문법:
      - {a} OVER {b}    : 분수
      - SQRT {x}        : 제곱근
      - LEFT ( RIGHT )  : 자동 크기 괄호
      - ^, _            : 위/아래 첨자
      - #               : 줄바꿈
      - &               : 정렬 탭
      - TIMES            : 곱셈 기호
      - SUM, INT, PROD  : 큰 연산자
    """
    eq = latex.strip()

    # align 환경의 줄바꿈: \\ → #
    eq = re.sub(r'\\\\', ' # ', eq)

    # \frac{a}{b} → {a} OVER {b} (중첩 중괄호 지원)
    eq = _replace_frac(eq)

    # \sqrt 변환 (중첩 중괄호 지원)
    eq = _replace_sqrt(eq)

    # \left \right → LEFT RIGHT
    eq = re.sub(r'\\left\s*\[', 'LEFT [ ', eq)
    eq = re.sub(r'\\right\s*\]', ' RIGHT ]', eq)
    eq = re.sub(r'\\left\s*\(', 'LEFT ( ', eq)
    eq = re.sub(r'\\right\s*\)', ' RIGHT )', eq)
    eq = re.sub(r'\\left\s*\\\{', 'LEFT lbrace ', eq)
    eq = re.sub(r'\\right\s*\\\}', ' RIGHT rbrace', eq)
    eq = re.sub(r'\\left\s*\|', 'LEFT | ', eq)
    eq = re.sub(r'\\right\s*\|', ' RIGHT |', eq)
    eq = re.sub(r'\\left\s*\\.', '', eq)   # \left. (invisible)
    eq = re.sub(r'\\right\s*\\.', '', eq)  # \right.

    # 연산자
    eq = eq.replace('\\cdot', 'CDOT')
    eq = eq.replace('\\times', 'TIMES')
    eq = eq.replace('\\div', 'DIV')
    eq = eq.replace('\\pm', '+-')
    eq = eq.replace('\\mp', '-+')
    eq = eq.replace('\\leq', '<=')
    eq = eq.replace('\\le', '<=')
    eq = eq.replace('\\geq', '>=')
    eq = eq.replace('\\ge', '>=')
    eq = eq.replace('\\neq', '<>')
    eq = eq.replace('\\ne', '<>')
    eq = eq.replace('\\approx', 'APPROX')
    eq = eq.replace('\\equiv', 'EQUIV')
    eq = eq.replace('\\infty', 'inf')
    eq = eq.replace('\\partial', 'partial')
    eq = eq.replace('\\nabla', 'nabla')
    # 화살표 (긴 이름부터 먼저 매칭)
    eq = eq.replace('\\Longleftrightarrow', 'DLLARROW')
    eq = eq.replace('\\Longrightarrow', 'DLARROW')
    eq = eq.replace('\\Longleftarrow', 'DLLARROW')
    eq = eq.replace('\\longleftrightarrow', 'LLARROW')
    eq = eq.replace('\\longrightarrow', 'LARROW')
    eq = eq.replace('\\longleftarrow', 'LARROW')
    eq = eq.replace('\\leftrightarrow', 'LRARROW')
    eq = eq.replace('\\Leftrightarrow', 'DLRARROW')
    eq = eq.replace('\\rightarrow', '->')
    eq = eq.replace('\\leftarrow', '<-')
    eq = eq.replace('\\Rightarrow', 'DARROW')
    eq = eq.replace('\\Leftarrow', 'DLARROW')
    eq = eq.replace('\\uparrow', 'UARROW')
    eq = eq.replace('\\downarrow', 'DARROW')
    eq = eq.replace('\\Uparrow', 'DUARROW')
    eq = eq.replace('\\Downarrow', 'DDARROW')
    eq = eq.replace('\\nearrow', 'NEARROW')
    eq = eq.replace('\\searrow', 'SEARROW')
    eq = eq.replace('\\nwarrow', 'NWARROW')
    eq = eq.replace('\\swarrow', 'SWARROW')
    eq = eq.replace('\\mapsto', 'MAPSTO')
    eq = eq.replace('\\hookrightarrow', 'HOOKRARROW')
    eq = eq.replace('\\hookleftarrow', 'HOOKLARROW')
    eq = eq.replace('\\to', '->')
    eq = eq.replace('\\ldots', '...')
    eq = eq.replace('\\cdots', 'CDOTS')
    eq = eq.replace('\\vdots', 'VDOTS')
    eq = eq.replace('\\ddots', 'DDOTS')
    eq = eq.replace('\\in', 'IN')
    eq = eq.replace('\\subset', 'SUBSET')
    eq = eq.replace('\\supset', 'SUPSET')
    eq = eq.replace('\\cup', 'UNION')
    eq = eq.replace('\\cap', 'INTERSECTION')
    eq = eq.replace('\\forall', 'FORALL')
    eq = eq.replace('\\exists', 'EXISTS')

    # 큰 연산자
    eq = eq.replace('\\sum', 'SUM')
    eq = eq.replace('\\prod', 'PROD')
    eq = eq.replace('\\int', 'INT')
    eq = eq.replace('\\oint', 'OINT')
    eq = eq.replace('\\iint', 'DINT')
    eq = eq.replace('\\iiint', 'TINT')
    eq = eq.replace('\\lim', 'lim')

    # 함수 이름 (HwpEqn에서 동일)
    for fn in ['sin', 'cos', 'tan', 'cot', 'sec', 'csc',
               'log', 'ln', 'exp', 'max', 'min', 'det']:
        eq = eq.replace(f'\\{fn}', fn)

    # 그리스 문자 (HwpEqn에서 소문자 이름 그대로 사용)
    greek = [
        'alpha', 'beta', 'gamma', 'delta', 'epsilon', 'varepsilon',
        'zeta', 'eta', 'theta', 'vartheta', 'iota', 'kappa',
        'lambda', 'mu', 'nu', 'xi', 'pi', 'varpi',
        'rho', 'varrho', 'sigma', 'varsigma', 'tau', 'upsilon',
        'phi', 'varphi', 'chi', 'psi', 'omega',
        'Gamma', 'Delta', 'Theta', 'Lambda', 'Xi', 'Pi',
        'Sigma', 'Upsilon', 'Phi', 'Psi', 'Omega',
    ]
    for g in sorted(greek, key=len, reverse=True):
        eq = eq.replace(f'\\{g}', g)

    # 장식: \hat, \bar, \vec, \dot, \tilde, \overline
    eq = re.sub(r'\\hat\{([^}]*)\}', r'HAT {\1}', eq)
    eq = re.sub(r'\\bar\{([^}]*)\}', r'BAR {\1}', eq)
    eq = re.sub(r'\\vec\{([^}]*)\}', r'VEC {\1}', eq)
    eq = re.sub(r'\\dot\{([^}]*)\}', r'DOT {\1}', eq)
    eq = re.sub(r'\\ddot\{([^}]*)\}', r'DDOT {\1}', eq)
    eq = re.sub(r'\\tilde\{([^}]*)\}', r'TILDE {\1}', eq)
    eq = re.sub(r'\\overline\{([^}]*)\}', r'BAR {\1}', eq)

    # 행렬 환경
    def convert_matrix(m):
        env = m.group(1)
        body = m.group(2)
        # \\ → #, & 유지
        body = re.sub(r'\\\\', ' # ', body)
        hwp_cmd = {
            'matrix': 'MATRIX',
            'pmatrix': 'PMATRIX',
            'bmatrix': 'BMATRIX',
            'vmatrix': 'DMATRIX',
            'cases': 'CASES',
        }.get(env, 'MATRIX')
        return f'{hwp_cmd} {{ {body} }}'
    eq = re.sub(
        r'\\begin\{(matrix|pmatrix|bmatrix|vmatrix|cases)\}(.*?)'
        r'\\end\{\1\}',
        convert_matrix, eq, flags=re.DOTALL
    )

    # 간격 명령어
    eq = re.sub(r'\\[,;!]', '`', eq)  # ` = quarter space in HwpEqn
    eq = eq.replace('\\quad', '~~')
    eq = eq.replace('\\qquad', '~~~~')

    # \text{...} → "..."
    eq = re.sub(r'\\text\{([^}]*)\}', r'"\1"', eq)
    eq = re.sub(r'\\mathrm\{([^}]*)\}', r'\1', eq)
    eq = re.sub(r'\\mathbf\{([^}]*)\}', r'bold \1', eq)

    # 남은 알 수 없는 \command → 이름만
    eq = re.sub(r'\\([a-zA-Z]+)', r'\1', eq)

    # 연속 공백 정리
    eq = re.sub(r' +', ' ', eq)

    return eq.strip()


def _split_align_to_hwpeqn_lines(latex: str) -> list[str]:
    """align/align* 환경의 각 줄을 분리하여 HwpEqn 리스트로 반환합니다.
    \\\\ 기준으로 나누고 각 줄을 개별 HwpEqn으로 변환합니다."""
    # \\ 기준으로 줄 분리
    lines = re.split(r'\\\\', latex)
    result = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # & 정렬 기호 제거
        line = line.replace('&', '')
        result.append(_latex_to_hwpeqn(line))
    return result


# ============================================================
# section0.xml 생성기
# ============================================================

class SectionBuilder:
    """Skeleton.hwpx의 section0.xml 포맷에 맞는 XML을 생성합니다."""

    # Skeleton.hwpx의 첫 번째 문단에 포함된 secPr (페이지 설정)
    # 이 부분은 반드시 첫 문단에 포함되어야 합니다.
    SEC_PR = (
        '<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" '
        'tabStop="8000" '
        'outlineShapeIDRef="1" memoShapeIDRef="0" '
        'textVerticalWidthHead="0" masterPageCnt="0">'
        '<hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/>'
        '<hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>'
        '<hp:visibility hideFirstHeader="0" hideFirstFooter="0" '
        'hideFirstMasterPage="0" border="SHOW_ALL" fill="SHOW_ALL" '
        'hideFirstPageNum="0" hideFirstEmptyLine="0" showLineNumber="0"/>'
        '<hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>'
        '<hp:pagePr landscape="WIDELY" width="59528" height="84186" '
        'gutterType="LEFT_ONLY">'
        '<hp:margin header="4252" footer="4252" gutter="0" '
        'left="8504" right="8504" top="5668" bottom="4252"/>'
        '</hp:pagePr>'
        '<hp:footNotePr>'
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" '
        'suffixChar=")" supscript="0"/>'
        '<hp:noteLine length="-1" type="SOLID" width="0.12 mm" color="#000000"/>'
        '<hp:noteSpacing betweenNotes="283" belowLine="567" aboveLine="850"/>'
        '<hp:numbering type="CONTINUOUS" newNum="1"/>'
        '<hp:placement place="EACH_COLUMN" beneathText="0"/>'
        '</hp:footNotePr>'
        '<hp:endNotePr>'
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" '
        'suffixChar=")" supscript="0"/>'
        '<hp:noteLine length="14692344" type="SOLID" width="0.12 mm" color="#000000"/>'
        '<hp:noteSpacing betweenNotes="0" belowLine="567" aboveLine="850"/>'
        '<hp:numbering type="CONTINUOUS" newNum="1"/>'
        '<hp:placement place="END_OF_DOCUMENT" beneathText="0"/>'
        '</hp:endNotePr>'
        '<hp:pageBorderFill type="BOTH" borderFillIDRef="1" textBorder="PAPER" '
        'headerInside="0" footerInside="0" fillArea="PAPER">'
        '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        '</hp:pageBorderFill>'
        '<hp:pageBorderFill type="EVEN" borderFillIDRef="1" textBorder="PAPER" '
        'headerInside="0" footerInside="0" fillArea="PAPER">'
        '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        '</hp:pageBorderFill>'
        '<hp:pageBorderFill type="ODD" borderFillIDRef="1" textBorder="PAPER" '
        'headerInside="0" footerInside="0" fillArea="PAPER">'
        '<hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        '</hp:pageBorderFill>'
        '</hp:secPr>'
        '<hp:ctrl>'
        '<hp:colPr id="" type="NEWSPAPER" layout="LEFT" '
        'colCount="1" sameSz="1" sameGap="0"/>'
        '</hp:ctrl>'
    )

    @staticmethod
    def _make_lineseg(height: int = 1000) -> str:
        """주어진 높이에 맞는 linesegarray를 생성합니다.
        spacing은 고정 600 (기본 줄간 간격, 한글 참고 파일과 동일)."""
        baseline = int(height * 0.85)
        return (
            '<hp:linesegarray>'
            f'<hp:lineseg textpos="0" vertpos="0" vertsize="{height}" '
            f'textheight="{height}" baseline="{baseline}" '
            f'spacing="600" '
            f'horzpos="0" horzsize="42520" flags="393216"/>'
            '</hp:linesegarray>'
        )

    def __init__(self, doc: Node, auto_numbering: bool = True):
        self.doc = doc
        self.parts: list[str] = []
        self.is_first_para = True
        self.eq_id_counter = 0
        self.auto_numbering = auto_numbering
        self.title = ""
        self.author = ""
        self.date = ""
        for child in doc.children:
            if child.type == NodeType.TITLE:
                self.title = child.content
            elif child.type == NodeType.AUTHOR:
                self.author = child.content
            elif child.type == NodeType.DATE:
                self.date = child.content

    def build(self) -> str:
        self.parts = []
        self.parts.append(
            '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
        )
        self.parts.append(f'<hs:sec {NS_DECLS}>')

        section_counter = [0, 0, 0]

        for node in self.doc.children:
            if node.type == NodeType.MAKETITLE:
                if self.title:
                    self._add_para(self.title, bold=True, size="1600",
                                   align="CENTER")
                if self.author:
                    self._add_para(self.author, align="CENTER")
                if self.date:
                    self._add_para(self.date, align="CENTER")
                self._add_para("")  # 빈 줄

            elif node.type == NodeType.SECTION:
                if self.auto_numbering:
                    section_counter[0] += 1
                    section_counter[1] = 0
                    section_counter[2] = 0
                    heading = f"{section_counter[0]}. {node.content}"
                else:
                    heading = node.content
                self._add_para(heading, bold=True, size="1400")

            elif node.type == NodeType.SUBSECTION:
                if self.auto_numbering:
                    section_counter[1] += 1
                    section_counter[2] = 0
                    heading = (f"{section_counter[0]}.{section_counter[1]}. "
                               f"{node.content}")
                else:
                    heading = node.content
                self._add_para(heading, bold=True, size="1200")

            elif node.type == NodeType.SUBSUBSECTION:
                if self.auto_numbering:
                    section_counter[2] += 1
                    heading = (f"{section_counter[0]}.{section_counter[1]}."
                               f"{section_counter[2]}. {node.content}")
                else:
                    heading = node.content
                self._add_para(heading, bold=True, size="1100")

            elif node.type == NodeType.PARAGRAPH:
                self._add_rich_para(node.children)

            elif node.type == NodeType.MATH_DISPLAY:
                self._add_equation_para(node.content)

            elif node.type in (NodeType.ITEMIZE, NodeType.ENUMERATE):
                is_numbered = (node.type == NodeType.ENUMERATE)
                for idx, item in enumerate(node.children, 1):
                    prefix = f"{idx}. " if is_numbered else "\u2022 "
                    self._add_list_item(item, prefix)

        self.parts.append('</hs:sec>')
        return ''.join(self.parts)

    def _start_para(self, para_pr="0", style="0"):
        """문단 시작. 첫 문단에는 secPr을 포함합니다."""
        self.parts.append(
            f'<hp:p id="0" paraPrIDRef="{para_pr}" styleIDRef="{style}" '
            f'pageBreak="0" columnBreak="0" merged="0">'
        )
        if self.is_first_para:
            self.parts.append(f'<hp:run charPrIDRef="0">{self.SEC_PR}</hp:run>')
            self.is_first_para = False

    def _end_para(self, line_height: int = 1000):
        """문단 종료. line_height는 이 문단의 최대 높이 (기본 1000 = 일반 텍스트)."""
        self.parts.append(self._make_lineseg(line_height))
        self.parts.append('</hp:p>')

    def _add_para(self, text, bold=False, size=None, align=None):
        """단순 텍스트 문단"""
        self._start_para()
        char_pr = "0"  # Skeleton의 기본 charPr
        self.parts.append(f'<hp:run charPrIDRef="{char_pr}">')
        self.parts.append(f'<hp:t>{_esc(text)}</hp:t>')
        self.parts.append('</hp:run>')
        self._end_para()

    def _add_rich_para(self, children):
        """서식이 적용된 문단.
        한글 실제 구조: 하나의 <hp:run> 안에 <hp:t>텍스트</hp:t> <hp:equation.../> <hp:t>텍스트</hp:t>
        서식이 다르면 별도 run으로 분리.
        """
        self._start_para()
        max_height = 1000  # 이 문단의 최대 높이 추적

        # 같은 서식의 연속 노드를 하나의 run으로 묶기
        i = 0
        while i < len(children):
            node = children[i]

            if node.type == NodeType.TEXT:
                self.parts.append('<hp:run charPrIDRef="0">')
                self.parts.append(f'<hp:t>{_esc(node.content)}</hp:t>')
                j = i + 1
                while j < len(children) and children[j].type in (
                        NodeType.MATH_INLINE, NodeType.MATH_DISPLAY):
                    eq_node = children[j]
                    hwp_eq = _latex_to_hwpeqn(eq_node.content)
                    h = self._emit_equation(hwp_eq, line_mode="CHAR",
                                            in_run=True)
                    max_height = max(max_height, h)
                    j += 1
                    if j < len(children) and children[j].type == NodeType.TEXT:
                        self.parts.append(
                            f'<hp:t>{_esc(children[j].content)}</hp:t>')
                        j += 1
                    else:
                        self.parts.append('<hp:t/>')
                self.parts.append('</hp:run>')
                i = j

            elif node.type in (NodeType.MATH_INLINE, NodeType.MATH_DISPLAY):
                hwp_eq = _latex_to_hwpeqn(node.content)
                self.parts.append('<hp:run charPrIDRef="0">')
                h = self._emit_equation(hwp_eq, line_mode="CHAR",
                                        in_run=True)
                max_height = max(max_height, h)
                self.parts.append('<hp:t/>')
                self.parts.append('</hp:run>')
                i += 1

            elif node.type == NodeType.BOLD:
                self.parts.append('<hp:run charPrIDRef="1">')
                for child in node.children:
                    if child.type == NodeType.TEXT:
                        self.parts.append(
                            f'<hp:t>{_esc(child.content)}</hp:t>')
                self.parts.append('</hp:run>')
                i += 1

            elif node.type == NodeType.ITALIC:
                self.parts.append('<hp:run charPrIDRef="2">')
                for child in node.children:
                    if child.type == NodeType.TEXT:
                        self.parts.append(
                            f'<hp:t>{_esc(child.content)}</hp:t>')
                self.parts.append('</hp:run>')
                i += 1

            elif node.type == NodeType.UNDERLINE:
                self.parts.append('<hp:run charPrIDRef="3">')
                for child in node.children:
                    if child.type == NodeType.TEXT:
                        self.parts.append(
                            f'<hp:t>{_esc(child.content)}</hp:t>')
                self.parts.append('</hp:run>')
                i += 1

            else:
                i += 1

        self._end_para(line_height=max_height)

    @staticmethod
    def _estimate_eq_height(hwp_script: str) -> int:
        """HwpEqn 스크립트의 렌더링 높이를 넉넉하게 추정합니다 (HWPUNIT).
        한글이 열 때 이 값으로 줄 높이를 잡으므로 충분히 크게 설정합니다.
        한글 참고: 단순 변수 x → 1125, 적분 수식 → 2800"""
        base = 1100  # baseUnit과 동일

        # 각 요소가 높이에 미치는 영향을 누적
        multiplier = 1.0
        has_frac = 'OVER' in hwp_script
        has_big_op = any(op in hwp_script
                         for op in ['INT', 'SUM', 'PROD', 'OINT',
                                    'DINT', 'TINT'])
        has_sup_sub = ('^' in hwp_script or '_' in hwp_script)
        has_sqrt = 'SQRT' in hwp_script or 'ROOT' in hwp_script

        if has_frac:
            multiplier = max(multiplier, 2.8)
        if has_big_op:
            multiplier = max(multiplier, 3.0)
        if has_frac and has_big_op:
            multiplier = max(multiplier, 3.5)
        if has_sup_sub and not has_frac and not has_big_op:
            multiplier = max(multiplier, 1.5)
        if has_sqrt:
            multiplier = max(multiplier, 1.8)
        if has_frac and has_sqrt:
            multiplier = max(multiplier, 3.2)

        return int(base * multiplier)

    def _emit_equation(self, hwp_script: str, line_mode: str = "CHAR",
                       in_run: bool = False) -> int:
        """hp:equation 수식 객체를 삽입합니다. 추정 높이를 반환합니다."""
        self.eq_id_counter += 1
        eq_id = 2117792320 + self.eq_id_counter

        # 수식 크기 추정
        height = self._estimate_eq_height(hwp_script)
        script_len = len(hwp_script)
        width = max(600, min(40000, script_len * 250))
        base_line = max(50, min(90, int(85 * 1100 / height)))

        if not in_run:
            self.parts.append('<hp:run charPrIDRef="0">')

        margin_v = max(200, int(height * 0.15))

        self.parts.append(
            f'<hp:equation id="{eq_id}" zOrder="{self.eq_id_counter - 1}"'
            f' numberingType="EQUATION"'
            f' textWrap="TOP_AND_BOTTOM" textFlow="BOTH_SIDES"'
            f' lock="0" dropcapstyle="None"'
            f' version="Equation Version 60"'
            f' baseLine="{base_line}"'
            f' textColor="#000000"'
            f' baseUnit="1100"'
            f' lineMode="{line_mode}"'
            f' font="HYhwpEQ">'
            f'<hp:sz width="{width}" widthRelTo="ABSOLUTE"'
            f' height="{height}" heightRelTo="ABSOLUTE" protect="0"/>'
            f'<hp:pos treatAsChar="1" affectLSpacing="0"'
            f' flowWithText="1" allowOverlap="0"'
            f' holdAnchorAndSO="0"'
            f' vertRelTo="PARA" horzRelTo="PARA"'
            f' vertAlign="TOP" horzAlign="LEFT"'
            f' vertOffset="0" horzOffset="0"/>'
            f'<hp:outMargin left="56" right="56"'
            f' top="{margin_v}" bottom="{margin_v}"/>'
            f'<hp:shapeComment>수식입니다.</hp:shapeComment>'
            f'<hp:script>{_esc(hwp_script)}</hp:script>'
            f'</hp:equation>'
        )

        if not in_run:
            self.parts.append('<hp:t/>')
            self.parts.append('</hp:run>')

        return height

    def _add_equation_para(self, latex_math):
        """수식 전용 문단. \\\\ 기준으로 줄마다 별도 수식 객체를 생성합니다."""
        lines = _split_align_to_hwpeqn_lines(latex_math)
        if not lines:
            lines = [_latex_to_hwpeqn(latex_math)]
        for line in lines:
            self._start_para()
            self.parts.append('<hp:run charPrIDRef="0">')
            eq_height = self._emit_equation(line, line_mode="CHAR",
                                            in_run=True)
            self.parts.append('<hp:t/>')
            self.parts.append('</hp:run>')
            self._end_para(line_height=eq_height)

    def _add_list_item(self, item, prefix):
        """목록 항목. 접두사 + 내용을 하나의 문단으로."""
        # 접두사를 첫 번째 텍스트 노드 앞에 붙이기
        children = list(item.children)
        if children and children[0].type == NodeType.TEXT:
            children[0] = Node(NodeType.TEXT,
                               content=prefix + children[0].content)
        else:
            children.insert(0, Node(NodeType.TEXT, content=prefix))
        self._add_rich_para(children)


# ============================================================
# HWPX 패키징
# ============================================================

def create_hwpx(doc: Node, output_path: str, auto_numbering: bool = True):
    """Skeleton.hwpx 템플릿을 기반으로 section0.xml을 교체하여 HWPX를 생성합니다."""
    ensure_skeleton()

    builder = SectionBuilder(doc, auto_numbering=auto_numbering)
    new_section_xml = builder.build()

    with zipfile.ZipFile(SKELETON_PATH, 'r') as src:
        with zipfile.ZipFile(output_path, 'w') as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == 'Contents/section0.xml':
                    # 새로운 section0.xml로 교체
                    data = new_section_xml.encode('utf-8')
                if item.filename == 'mimetype':
                    # mimetype은 반드시 비압축
                    dst.writestr(item.filename, data,
                                 compress_type=zipfile.ZIP_STORED)
                else:
                    dst.writestr(item.filename, data,
                                 compress_type=zipfile.ZIP_DEFLATED)

    print(f"변환 완료: {output_path}")


# ============================================================
# 메인
# ============================================================

def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = (sys.argv[2] if len(sys.argv) >= 3
                   else os.path.splitext(input_path)[0] + '.hwpx')

    if not os.path.isfile(input_path):
        print(f"오류: 파일을 찾을 수 없습니다: {input_path}")
        sys.exit(1)

    with open(input_path, 'r', encoding='utf-8') as f:
        latex_source = f.read()

    print(f"파싱 중: {input_path}")
    parser = LaTeXParser(latex_source)
    is_md = parser._is_markdown()
    doc = parser.parse()

    create_hwpx(doc, output_path, auto_numbering=not is_md)


if __name__ == '__main__':
    main()
