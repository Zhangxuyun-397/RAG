import hashlib
import threading


class DocVersionStore:
    """
    P1-4：状态收进类并用锁保护；
    P1-5：并发防重（演示用锁，真实数据库用部分唯一索引：
           UNIQUE (filename, department_id) WHERE is_current = true）。
    """
    def __init__(self):
        self._lock = threading.Lock()
        self._seq = 0
        self.documents = {}
        self.vectors = []

    def calc_checksum(self, file_bytes: bytes) -> str:
        """P1-5：真实文件是二进制（pdf/docx），统一按原始字节算 SHA256。"""
        if not isinstance(file_bytes, (bytes, bytearray)):
            raise TypeError("file_bytes 必须为 bytes，不能传字符串")
        return hashlib.sha256(file_bytes).hexdigest()

    def _find_current(self, filename: str, department_id: str):
        for d in self.documents.values():
            if (
                d["filename"] == filename
                and d["department_id"] == department_id
                and d["is_current"] is True
            ):
                return d
        return None

    def upload_doc(
        self,
        filename: str,
        department_id: str,
        file_bytes: bytes,
        chapter: str = "第1章",
        page: int = 1,
        score: float = 0.95
    ):
        """
        注意：chapter="第1章"、page=1、score=0.95、text=content[:200]
        均为 mock 占位值；真实项目应从切片器/向量检索结果取。
        """
        checksum = self.calc_checksum(file_bytes)
        content = file_bytes.decode("utf-8", errors="ignore")

        with self._lock:
            current = self._find_current(filename, department_id)

            # 指纹相同：不升版
            if current and current["checksum"] == checksum:
                return {
                    "message": "内容没有变化，不升版",
                    "doc_id": current["id"],
                    "version": current["version"],
                    "is_current": True
                }

            # 指纹不同：升版
            if current:
                self._seq += 1
                new_id = self._seq
                new_version = current["version"] + 1

                # 旧版文档标记同步失效
                current["is_current"] = False
                current["superseded_by"] = new_id

                # 旧版向量切片同步失效
                for v in self.vectors:
                    if v["doc_id"] == current["id"]:
                        v["is_current"] = False

                self.documents[new_id] = {
                    "id": new_id,
                    "filename": filename,
                    "department_id": department_id,
                    "department": department_id,
                    "version": new_version,
                    "checksum": checksum,
                    "content": content,
                    "is_current": True,
                    "superseded_by": None
                }
                self.vectors.append({
                    "doc_id": new_id,
                    "version": new_version,
                    "is_current": True,
                    "department_id": department_id,
                    "department": department_id,
                    "chapter": chapter,
                    "page": page,
                    "text": content[:200],
                    "score": score
                })

                return {
                    "message": "升版成功",
                    "doc_id": new_id,
                    "version": new_version,
                    "is_current": True,
                    "superseded_doc_id": current["id"]
                }

            # 新建 v1
            self._seq += 1
            new_id = self._seq
            self.documents[new_id] = {
                "id": new_id,
                "filename": filename,
                "department_id": department_id,
                "department": department_id,
                "version": 1,
                "checksum": checksum,
                "content": content,
                "is_current": True,
                "superseded_by": None
            }
            self.vectors.append({
                "doc_id": new_id,
                "version": 1,
                "is_current": True,
                "department_id": department_id,
                "department": department_id,
                "chapter": chapter,
                "page": page,
                "text": content[:200],
                "score": score
            })

            return {
                "message": "新建成功",
                "doc_id": new_id,
                "version": 1,
                "is_current": True
            }

    def get_current_vectors(self, department=None):
        """检索兜底：始终带 is_current=True 过滤，可选按部门过滤。"""
        res = [v for v in self.vectors if v["is_current"] is True]
        if department is not None:
            res = [v for v in res if v.get("department") == department]
        return res


doc_store = DocVersionStore()
documents = doc_store.documents
vectors = doc_store.vectors


def calc_checksum(file_bytes: bytes) -> str:
    return doc_store.calc_checksum(file_bytes)


def upload_doc(filename: str, department_id: str, file_bytes: bytes, chapter="第1章", page=1, score=0.95):
    return doc_store.upload_doc(
        filename=filename,
        department_id=department_id,
        file_bytes=file_bytes,
        chapter=chapter,
        page=page,
        score=score
    )


def get_current_vectors(department=None):
      return doc_store.get_current_vectors(department=department)