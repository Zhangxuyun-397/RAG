from audit_table import audits, audit_store
import csv
import io
from datetime import datetime


def check_admin(user):
    """
    P0-3 修复：
      权限默认拒绝，role 不设默认值；
      必须传入可信登录用户对象（dict），不能由调用方自己声明 role="admin"。
    """
    role = user.get("role") if isinstance(user, dict) else None
    if role != "admin":
        raise PermissionError("403 Forbidden: 只有管理员能查审计")


def _to_timestamp(val):
    """统一把 float / datetime / ISO 字符串转为 float 时间戳。"""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, datetime):
        return val.timestamp()
    if isinstance(val, str):
        return datetime.fromisoformat(val).timestamp()
    raise ValueError("时间参数必须是 float 时间戳、datetime 或 ISO 字符串")


def _apply_filters(
    res,
    user=None,
    department=None,
    start_time=None,
    end_time=None,
    is_refusal=None
):
    start_ts = _to_timestamp(start_time)
    end_ts = _to_timestamp(end_time)

    if user:
        res = [a for a in res if a["user"] == user]
    if department:
        res = [a for a in res if a["department"] == department]
    if is_refusal is not None:
        res = [a for a in res if a["is_refusal"] == is_refusal]
    if start_ts is not None:
        res = [a for a in res if a["created_at"] >= start_ts]
    if end_ts is not None:
        res = [a for a in res if a["created_at"] <= end_ts]
    return res


def list_audits(
    user,
    user_filter=None,
    department=None,
    start_time=None,
    end_time=None,
    is_refusal=None,
    page: int = 1,
    page_size: int = 20
):
    """
    P1-6 修复：
      支持 user / department / start_time / end_time / is_refusal 筛选，
      支持 page / page_size 分页。
    """
    check_admin(user)
    res = _apply_filters(
        audits,
        user=user_filter,
        department=department,
        start_time=start_time,
        end_time=end_time,
        is_refusal=is_refusal
    )
    total = len(res)
    page = max(1, int(page))
    page_size = max(1, int(page_size))
    start = (page - 1) * page_size
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": res[start:start + page_size]
    }


def audit_detail(audit_id: int, user):
    """
    P1-4：查不到返回 None，调用方必须处理“记录不存在”，不能当正常结果。
    """
    check_admin(user)
    for a in audits:
        if a["id"] == audit_id:
            return a
    return None


def export_csv(
    user,
    user_filter=None,
    department=None,
    start_time=None,
    end_time=None,
    is_refusal=None
):
    """
    P1-6 修复：
      导出复用同一套筛选条件；限定导出列；敏感导出记录一条日志。
    """
    check_admin(user)
    res = _apply_filters(
        audits,
        user=user_filter,
        department=department,
        start_time=start_time,
        end_time=end_time,
        is_refusal=is_refusal
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "id", "user", "department", "question", "answer",
        "is_refusal", "latency_ms", "model_name", "config_version", "created_at"
    ])
    for a in res:
        writer.writerow([
            a["id"], a["user"], a["department"], a["question"],
            a["answer"], a["is_refusal"], a["latency_ms"],
            a["model_name"], a["config_version"],
            datetime.fromtimestamp(a["created_at"]).isoformat()
        ])

    # 敏感导出操作留痕
    audit_store.add_export_log(
        operator=user.get("username", "admin"),
        filters={
            "user": user_filter,
            "department": department,
            "start_time": start_time,
            "end_time": end_time,
            "is_refusal": is_refusal
        },
        exported_count=len(res)
    )
    return output.getvalue()