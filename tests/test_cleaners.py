from docintel.etl import cleaners


def test_normalize_strips_bom_and_fullwidth():
    raw = "\ufeff　ＡＢＣ１２３，测试\r\n\r\n\r\n正文"
    out = cleaners.normalize(raw)
    assert "\ufeff" not in out
    assert "ABC123" in out
    assert "\r" not in out
    assert "\n\n\n" not in out


def test_mask_pii_masks_phone_email_and_id():
    text = "联系 13858745058 或 1953655561@qq.com，身份证 330203199001011234"
    masked, hits = cleaners.mask_pii(text)
    assert hits == 3
    assert "13858745058" not in masked
    assert "138****5058" in masked
    assert "1***@qq.com" in masked
    assert "330203" in masked and "1234" in masked


def test_drop_noise_removes_page_numbers_and_repeated_headers():
    text = "公司内部资料\n正文第一段\n第 1 页\n公司内部资料\n正文第二段\n公司内部资料\n-----\n结尾"
    out = cleaners.drop_noise(text)
    assert "第 1 页" not in out
    assert "-----" not in out
    assert out.count("公司内部资料") == 0
    assert "正文第一段" in out and "结尾" in out


def test_clean_pipeline_returns_hit_count():
    text, hits = cleaners.clean("邮箱 a.b@example.com\n\n\n\n结束")
    assert hits == 1
    assert "a***@example.com" in text
