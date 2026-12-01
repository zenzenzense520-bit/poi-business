"""Step 4 课程小论文 Word 自动化生成测试。"""

from __future__ import annotations

from pathlib import Path

from docx import Document

from poi_business.geostats.build_paper import build_paper_docx


def test_build_paper_docx_generates_clean_document(tmp_path: Path) -> None:
    out_docx = tmp_path / "paper_test.docx"
    result = build_paper_docx(out_path=out_docx)
    assert result.exists() and result.stat().st_size > 100_000

    doc = Document(str(result))
    all_text = "\n".join(p.text for p in doc.paragraphs)
    for t in doc.tables:
        for row in t.rows:
            all_text += "\n" + "\t".join(c.text for c in row.cells)

    assert len(doc.tables) == 7
    assert "表 1" in all_text and "表 6B" in all_text
    assert "图 1 " in all_text and "图 10 " in all_text
    assert "`" not in all_text
    assert "**" not in all_text
    assert "AMAP_KEY" not in all_text
    assert "D:\\" not in all_text and "C:\\Users" not in all_text
