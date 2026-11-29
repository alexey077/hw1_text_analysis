"""Smoke-test the packaged UI and its evaluation API against a running server."""

import argparse
import json
from urllib.request import Request, urlopen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8978")
    args = parser.parse_args()
    base = args.url.rstrip("/")

    def request(path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        req = Request(base + path, data=body, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=30) as response:
            assert response.status == 200, path
            return response.headers, response.read()

    def json_request(path, data=None):
        return json.loads(request(path, data)[1])

    headers, page = request("/")
    assert "text/html" in headers["Content-Type"]
    assert b'/ui/app.js' in page and b'/ui/styles.css' in page
    for asset in ["app.js", "styles.css", "icons.svg", "favicon.svg"]:
        assert len(request("/ui/" + asset)[1]) > 100
    metadata = json_request("/api/ui/meta")
    assert metadata["law_count"] == 1055 and "0" in metadata["laws"]
    links = json_request("/detect", {"text": "п. 2 ст. 10 АПК РФ"})
    assert links == {"links": [{"law_id": 0, "article": "10", "point_article": "2", "subpoint_article": None}]}
    for suite in metadata["suites"]:
        report = json_request("/api/ui/evaluate", {"suite": suite["id"]})
        assert report["total"] == suite["count"]
        assert report["passed"] + report["failed"] == suite["count"]
        if suite['id'] != 'courts':
            assert report["passed"] == suite["count"] and report["failed"] == 0
            assert report["f1"] == 1
        else:
            assert all(case.get('source_url', '').startswith('https://sudact.ru/') for case in report['cases'])
        assert len(report["cases"]) == suite["count"]
        assert all(case["passed"] == (case["expected"] == case["actual"]) for case in report["cases"])
        print(f"UI suite {suite['id']}: {report['passed']}/{report['total']} ({report['duration_ms']:.1f} ms)")
    print("Web interface, assets, original /detect contract and evaluation reporting passed (court accuracy reported separately)")


if __name__ == "__main__":
    main()
