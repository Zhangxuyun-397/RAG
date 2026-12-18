import time
import threading
from typing import List, Dict, Any, Optional


class AuditStore:
    """
    内存演示版审计存储：
    - 用类收拢状态，避免散落全局变量；
    - 用 Lock 保护自增序号，防止并发撞号；
    - 真实落库时由 PostgreSQL audit_logs 表主键自增保证唯一，
      应用层不自己发号。
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._seq = 0
        self.records: List[Dict[str, Any]] = []
        self.export_logs: List[Dict[str, Any]] = []

    def create_record(
        self,
        user: str,
        department: str,
        question: str,
        answer: str,
        recalled_chunks: List[Dict[str, Any]],
        filter_condition: Dict[str, Any],
        citations: List[Dict[str, Any]],
        is_refusal: bool,
        latency_ms: int,
        model_name: str,
        config_version: str
    ) -> Dict[str, Any]:
        with self._lock:
            self._seq += 1
            record = {
                "id": self._seq,
                "user": user,
                "department": department,
                "question": question,
                "answer": answer,
                "recalled_chunks": recalled_chunks,
                "filter_condition": filter_condition,
                "citations": citations,
                "is_refusal": is_refusal,
                "latency_ms": latency_ms,
                "model_name": model_name,
                "config_version": config_version,
                "created_at": time.time()
            }
            self.records.append(record)
            return record

    def add_export_log(self, operator: str, filters: Dict[str, Any], exported_count: int):
        """导出全公司问答原文属于敏感操作，记录一条导出日志。"""
        with self._lock:
            self.export_logs.append({
                "operator": operator,
                "filters": filters,
                "exported_count": exported_count,
                "created_at": time.time()
            })


audit_store = AuditStore()
audits = audit_store.records


def create_audit_record(
    user: str,
    department: str,
    question: str,
    answer: str,
    recalled_chunks: List[Dict[str, Any]],
    filter_condition: Dict[str, Any],
    citations: List[Dict[str, Any]],
    is_refusal: bool,
    latency_ms: int,
    model_name: str,
    config_version: str
) -> Dict[str, Any]:
    return audit_store.create_record(
        user=user,
        department=department,
        question=question,
        answer=answer,
        recalled_chunks=recalled_chunks,
        filter_condition=filter_condition,
        citations=citations,
        is_refusal=is_refusal,
        latency_ms=latency_ms,
        model_name=model_name,
        config_version=config_version
    )