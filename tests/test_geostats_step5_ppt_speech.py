"""Step 5 地统计 16:9 PPTX 与 8 分钟演讲稿自动化生成及 QA 门禁测试。"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from pptx import Presentation

from poi_business.geostats.build_ppt import audit_presentation, build_presentation
from poi_business.geostats.build_speech import build_speech_docs


def test_build_ppt_and_zero_qa_defects(tmp_path: Path) -> None:
    out_ppt = tmp_path / "deck.pptx"
    out_qa = tmp_path / "qa.md"
    result = build_presentation(out_path=out_ppt, qa_path=out_qa)
    assert result.exists() and result.stat().st_size > 100_000
    assert out_qa.exists()

    prs = Presentation(str(result))
    assert len(prs.slides) == 15
    report, defects = audit_presentation(prs)
    assert defects == 0, f"发现 PPT 排版/碰撞缺陷:\n{report}"

    # 每页均需写入演讲者备注且不得泄露本地路径或 API 密钥
    for idx, slide in enumerate(prs.slides, start=1):
        notes = slide.notes_slide.notes_text_frame.text.strip()
        assert len(notes) > 20, f"P{idx:02d} 缺少演讲者备注"
        assert "D:\\" not in notes and "C:\\Users" not in notes
        assert "AMAP_KEY" not in notes


def test_build_speech_docs_clean(tmp_path: Path) -> None:
    out_md = tmp_path / "speech.md"
    out_docx = tmp_path / "speech.docx"
    md_p, docx_p = build_speech_docs(md_path=out_md, docx_path=out_docx)
    assert md_p.exists() and docx_p.exists()
    assert docx_p.stat().st_size > 20_000

    md_text = md_p.read_text(encoding="utf-8")
    assert "第 01 页" in md_text and "第 15 页" in md_text
    assert "Q1" in md_text and "Q7" in md_text
    assert "D:\\" not in md_text and "C:\\Users" not in md_text

    doc = Document(str(docx_p))
    docx_text = "\n".join(p.text for p in doc.paragraphs)
    for t in doc.tables:
        for row in t.rows:
            docx_text += "\n" + "\t".join(c.text for c in row.cells)
    assert "**" not in docx_text
    assert "`" not in docx_text
    assert "Q7" in docx_text
