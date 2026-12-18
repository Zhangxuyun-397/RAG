import time
from audit_table import create_audit_record

chat_history = []


def ask_and_audit(
    user: str,
    department: str,
    question: str,
    retrieve_fn,
    answer_fn,
    model_name: str = "demo-model",
    config_version: str = "v1"
):
    """
    P0-1 修复：
      用 time.perf_counter() 包住真实的 retrieve_fn（检索）与 answer_fn（生成），
      并设下限 max(1, ...) 避免极快调用取整为 0。
    P0-2 修复：
      filter_condition 只构造一次，检索和写审计共用同一个 flt。
    P1-7 修复：
      检索和生成一起放进 try，检索异常也会记录 is_refusal=True 的审计再抛出。
    """
    start = time.perf_counter()

    # 过滤条件只构造一次，检索和审计共用
    flt = {"is_current": True, "department": department}
    recalled_chunks = []

    try:
        # 1. 真实检索（按同一套过滤条件）
        recalled_chunks = retrieve_fn(flt)

        # 2. 真实生成回答
        answer, citations, is_refusal = answer_fn(question, recalled_chunks)
    except Exception as e:
        # 覆盖检索/模型异常失败路径：记录拒答/失败审计后继续抛出
        latency_ms = max(1, int((time.perf_counter() - start) * 1000))
        create_audit_record(
            user=user,
            department=department,
            question=question,
            answer=f"生成失败：{e}",
            recalled_chunks=recalled_chunks,
            filter_condition=flt,
            citations=[],
            is_refusal=True,
            latency_ms=latency_ms,
            model_name=model_name,
            config_version=config_version
        )
        raise

    # 3. 真实耗时（保证至少 1ms）
    latency_ms = max(1, int((time.perf_counter() - start) * 1000))

    # 4. 写聊天记录表（给前端展示，字段少，不动）
    chat_history.append({
        "id": len(chat_history) + 1,
        "question": question,
        "answer": answer,
        "time": time.time()
    })

    # 5. 自动写审计表（复用同一个 flt）
    audit = create_audit_record(
        user=user,
        department=department,
        question=question,
        answer=answer,
        recalled_chunks=recalled_chunks,
        filter_condition=flt,
        citations=citations,
        is_refusal=is_refusal,
        latency_ms=latency_ms,
        model_name=model_name,
        config_version=config_version
    )

    return {
          "answer": answer,
          "audit_id": audit["id"],
          "latency_ms": latency_ms
    }