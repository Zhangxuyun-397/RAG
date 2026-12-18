import time
from audit_table import audits, audit_store
from ask_and_audit import ask_and_audit
from admin_query import list_audits, audit_detail, export_csv
from doc_version import upload_doc, get_current_vectors, documents


def retrieve_fn(flt):
    """
    P0-2 修复：先按同一套过滤条件筛，再截断 [:3]。
    过滤条件由 ask_and_audit 构造并传入，审计复用同一个 flt。
    """
    all_current = get_current_vectors()
    recalled = [
        v for v in all_current
        if v.get("department") == flt["department"]
        and v.get("is_current") == flt["is_current"]
    ][:3]
    time.sleep(0.005)
    return recalled


def answer_fn(question, recalled_chunks):
    if not recalled_chunks:
        return "无相关依据，拒答", [], True
    top = recalled_chunks[0]
    answer = f"根据当前生效文档回答：{top['text']}"
    citations = [{
        "doc_id": top["doc_id"],
        "version": top["version"],
        "chapter": top["chapter"],
        "page": top["page"]
    }]
    time.sleep(0.005)
    return answer, citations, False


def test_acceptance():
    print("=== 验收开始 ===")

    # 1. 上传 v1（研发部 650元），向量 1 条
    r1 = upload_doc("报销制度.docx", "研发部", "报销标准 650 元".encode("utf-8"))
    assert r1["message"] == "新建成功" and r1["version"] == 1
    assert len(get_current_vectors()) == 1

    # 2. 上传同名同部门 v2（800元）→ 升版，旧版不召回
    r2 = upload_doc("报销制度.docx", "研发部", "报销标准 800 元".encode("utf-8"))
    assert r2["message"] == "升版成功" and r2["version"] == 2
    assert r2["superseded_doc_id"] == r1["doc_id"]

    cur_vectors = get_current_vectors()
    assert len(cur_vectors) == 1
    assert cur_vectors[0]["version"] == 2
    assert all(v["doc_id"] != r1["doc_id"] for v in cur_vectors), "旧版 v1 仍在召回"

    # 3. 跨部门文档：财务部文档不应被研发部召回
    upload_doc("财务制度.docx", "财务部", "财务标准 5000 元".encode("utf-8"))

    # 4. 提问 + 审计：只按 800 答，来源只有 v2，耗时 > 0，过滤条件真实生效
    before_audits = len(audits)
    res = ask_and_audit(
        user="zhangsan",
        department="研发部",
        question="报销标准是多少",
        retrieve_fn=retrieve_fn,
        answer_fn=answer_fn
    )
    assert "800" in res["answer"] and "650" not in res["answer"]
    assert res["latency_ms"] > 0, "耗时必须大于 0"

    assert len(audits) == before_audits + 1
    latest = audits[-1]
    assert latest["filter_condition"] == {"is_current": True, "department": "研发部"}
    assert all(c["version"] == 2 for c in latest["citations"])
    assert all(v["department"] == "研发部" for v in latest["recalled_chunks"])
    assert all(v["department"] != "财务部" for v in latest["recalled_chunks"])

    # 5. 重复上传相同内容 → 不升版，版本号不变
    r3 = upload_doc("报销制度.docx", "研发部", "报销标准 800 元".encode("utf-8"))
    assert r3["message"] == "内容没有变化，不升版"
    assert r3["version"] == 2

    # 6. 管理员查询/分页/时间筛选/详情/导出，导出复用筛选条件
    admin = {"username": "admin", "role": "admin"}

    page_data = list_audits(admin, user_filter="zhangsan", department="研发部", page=1, page_size=10)
    assert page_data["total"] == 1
    assert len(page_data["items"]) == 1

    now = time.time()
    page_time = list_audits(
        admin, department="研发部",
        start_time=now - 600, end_time=now + 600,
        page=1, page_size=10
    )
    assert page_time["total"] == 1
    page_time_empty = list_audits(
        admin, department="研发部",
        start_time=now + 3600,
        page=1, page_size=10
    )
    assert page_time_empty["total"] == 0

    assert audit_detail(1, admin) is not None
    assert audit_detail(999, admin) is None

    csv_text = export_csv(admin, user_filter="zhangsan", department="研发部")
    assert "800" in csv_text and "财务" not in csv_text

    # 导出敏感操作留痕
    assert len(audit_store.export_logs) == 1

    # 7. 普通用户 / 不传角色：查询/详情/导出全部 403
    normal_user = {"username": "zhangsan", "role": "user"}
    for fn in [
        lambda: list_audits(normal_user),
        lambda: audit_detail(1, normal_user),
        lambda: export_csv(normal_user),
        lambda: list_audits({}),
    ]:
        try:
            fn()
            raise AssertionError("普通用户/未授权用户不应通过")
        except PermissionError as e:
            assert "403" in str(e)

    # 8. 失败路径覆盖：模型异常时审计记录拒答且向上抛出
    def broken_answer_fn(question, recalled_chunks):
        raise RuntimeError("模型调用异常")

    before_err_audits = len(audits)
    try:
        ask_and_audit(
            user="zhangsan",
            department="研发部",
            question="触发模型异常",
            retrieve_fn=retrieve_fn,
            answer_fn=broken_answer_fn
        )
        raise AssertionError("模型异常路径未抛出")
    except RuntimeError as e:
        assert "模型调用异常" in str(e)

    assert len(audits) == before_err_audits + 1
    assert audits[-1]["is_refusal"] is True
    assert "生成失败" in audits[-1]["answer"]

    # 9. 失败路径覆盖：检索异常时也要写审计且 is_refusal=True
    def broken_retrieve_fn(flt):
        raise RuntimeError("检索调用异常")

    before_ret_err_audits = len(audits)
    try:
        ask_and_audit(
            user="zhangsan",
            department="研发部",
            question="触发检索异常",
            retrieve_fn=broken_retrieve_fn,
            answer_fn=answer_fn
        )
        raise AssertionError("检索异常路径未抛出")
    except RuntimeError as e:
        assert "检索调用异常" in str(e)

    assert len(audits) == before_ret_err_audits + 1
    assert audits[-1]["is_refusal"] is True
    assert "生成失败" in audits[-1]["answer"]

    print("=== 全部断言通过，验收成功 ===")


if __name__ == "__main__":
    test_acceptance()