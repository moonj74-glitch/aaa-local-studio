"""Synthetic connector regression for the exact lost-index-fingerprint finding."""
import json
from tests.test_studio import Studio

class LostIndexFingerprint(Studio):
    def test_receipt_hash_rejects_same_size_swap_after_index_hash_lost(self):
        result=self.cut()
        record=self.record(result["job"])
        info=json.loads(record.read_text())
        info.pop("sha256")
        record.write_text(json.dumps(info))
        proof=json.loads(self.result(result,"receipt.json").read_text())
        assert proof["sha256"]["review.mp4"]
        output=self.result(result)
        size=output.stat().st_size
        output.write_text(output.read_text().replace("A+B","X+Y"))
        assert output.stat().st_size==size
        checked=self.bridge.studio_result(result["job"])
        assert not checked["ok"],"existing receipt hash ignored after index hash lost"
