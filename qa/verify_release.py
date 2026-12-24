"""Check the evaluator's public links without a sign-in, cookies or a project token."""

import argparse
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def request(url, data=None, headers=None):
    req = Request(url, data=data, headers={"User-Agent": "ReviewDesk-release-check", **(headers or {})})
    with urlopen(req, timeout=40) as res:
        return res.status, res.headers, res.read()


def check(ok, description):
    if not ok:
        raise RuntimeError(description)
    print("PASS", description, flush=True)


def check_site(base):
    status, _, page = request(base + "/")
    check(status == 200 and b"/assets/hosted.js" in page and b"Review Desk" in page, "Workspace opens unsigned")
    _, _, info = request(base + "/api/health")
    check(json.loads(info).get("storage") == "browser", "Stateless analysis service responds")
    _, _, sample = request(base + "/api/sample.csv")
    check(sample.decode("utf-8-sig").splitlines() == (ROOT/"data/sample.csv").read_text(encoding="utf8").splitlines(),
          "Public sample matches the checked-in eight-row fixture")
    _, _, body = request(base+"/api/hosted/prepare?sample=true", b"")
    result = json.loads(body)
    while result["document"]["processed"] < len(result["document"]["reviews"]):
        previous = result["document"]["processed"]
        _, _, body = request(base+"/api/hosted/step", json.dumps({"document":result["document"]}).encode(),
                             {"Content-Type":"application/json"})
        result = json.loads(body)
        check(result["document"]["processed"] > previous, "Analysis made progress")
    report = result["report"]
    expected_model = json.loads((ROOT / "eval/results-local.json").read_text(encoding="utf8"))["provider"]
    check(all(report["run"].get(key) == value for key, value in expected_model.items()),
          "Public analysis uses the model and version in the published evaluation")
    check(report["intake"]["total"] == 8 and report["coverage"]["analyzed"] == 6, "Eight rows reconcile to six analyzed reviews")
    check(report["sentiments"] == dict(positive=1,negative=3,mixed=1,neutral=1), "Positive, negative, mixed and neutral match reference")
    check([(c["category"],c["count"]) for c in report["cards"]] == [("delivery",3),("checkout",1),("packaging",1)],
          "All three complaint categories and the blocker tie-break match")
    card = report["cards"][0]
    check(card["ids"] == ["R01","R02","R06"] and card["counterexample"]["review_id"] == "R04"
          and "3/6 (50.0%)" in result["markdown"], "Citations and exported improvement report match")
    status, headers, chunk = request(base+"/demo/review-desk-demo.mp4", headers={"Range":"bytes=0-95"})
    check(status==206 and headers.get_content_type()=="video/mp4" and len(chunk)==96
          and "bytes 0-95/" in headers.get("Content-Range",""), "Public video streams and supports seeking")
    _, _, video = request(base+"/demo/review-desk-demo.mp4")
    check(hashlib.sha256(video).digest() == hashlib.sha256((ROOT/"demo/review-desk-demo.mp4").read_bytes()).digest(),
          "Hosted video matches the local release byte for byte")
    _, _, markdown = request(base+"/demo/sample-report.md")
    check(markdown.decode("utf8").splitlines() == (ROOT/"demo/sample-report.md").read_text(encoding="utf8").splitlines(),
          "Hosted Gemini example matches the local report")
    _, _, script = request(base+"/demo/DEMO_SCRIPT.md")
    check(script.decode("utf8").splitlines() == (ROOT/"demo/DEMO_SCRIPT.md").read_text(encoding="utf8").splitlines(),
          "Public presenter script matches the timed recording script")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", default="https://growathon-2026-review-desk.vercel.app")
    parser.add_argument("--repo", default="Immortal-CyberGuy/growathon-2026-review-desk")
    parser.add_argument("--ref", default="main")
    parser.add_argument("--site-only", action="store_true")
    args = parser.parse_args()
    check_site(args.site.rstrip("/"))
    if not args.site_only:
        _, _, data = request("https://api.github.com/repos/"+args.repo)
        check(json.loads(data)["private"] is False, "GitHub repository is publicly readable")
        _, _, source = request(f"https://raw.githubusercontent.com/{args.repo}/{args.ref}/feedback/report.py")
        check(source.decode().splitlines() == (ROOT/"feedback/report.py").read_text(encoding="utf8").splitlines(),
              "Published report implementation matches this checkout")
        _, _, model = request(f"https://raw.githubusercontent.com/{args.repo}/{args.ref}/feedback/local_model.py")
        check(model.decode().splitlines() == (ROOT/"feedback/local_model.py").read_text(encoding="utf8").splitlines(),
              "Published model implementation matches this checkout")
        _, _, script = request(f"https://raw.githubusercontent.com/{args.repo}/{args.ref}/demo/DEMO_SCRIPT.md")
        check(script.decode("utf8").splitlines() == (ROOT/"demo/DEMO_SCRIPT.md").read_text(encoding="utf8").splitlines(),
              "Presenter script is publicly readable at the requested Git revision")


if __name__ == "__main__":
    main()
