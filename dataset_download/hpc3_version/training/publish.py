"""Publish the completed inference checkpoint as one Hub commit."""
import argparse
import json
from pathlib import Path
from huggingface_hub import HfApi, CommitOperationAdd, hf_hub_download

p=argparse.ArgumentParser()
p.add_argument("experiment")
p.add_argument("repository")
p.add_argument("--public",action="store_true")
args=p.parse_args()
state=Path("/work/training/runs")/args.experiment
if not (state/"complete").is_file():
    p.error("training has not completed")
spec=json.loads((state/"run_config.json").read_text())
ckpt=Path("/work/training/checkpoints/pi05_uavflow")/args.experiment/str(spec["steps"]-1)
files={str(f.relative_to(ckpt)):f for name in ("params","assets") for f in (ckpt/name).rglob("*") if f.is_file()}
if "assets/openpi/norm_stats.json" not in files or not any(k.startswith("params/") for k in files):
    p.error("missing inference checkpoint files")
here=Path(__file__).resolve().parent
files.update({"train.py":here/"train.py","uavflow_policy.py":here/"uavflow_policy.py",
              "run_config.json":state/"run_config.json","README.md":here/"MODEL.md"})
api=HfApi()
api.create_repo(args.repository,repo_type="model",private=not args.public,exist_ok=True)
repo=api.model_info(args.repository)
if repo.private == args.public:
    p.error("existing repository visibility differs from requested visibility")
existing={f.rfilename for f in repo.siblings}-{".gitattributes"}
if existing:
    if existing!=set(files) or json.loads(Path(hf_hub_download(args.repository,"run_config.json",revision=repo.sha)).read_text())!=spec:
        p.error("use a dedicated empty model repository")
result=api.create_commit(repo_id=args.repository,repo_type="model",parent_commit=repo.sha,
    operations=[CommitOperationAdd(path_in_repo=k,path_or_fileobj=v) for k,v in sorted(files.items())],
    commit_message=f"Publish UAV-Flow pi0.5 after {spec['steps']} updates")
print(result.commit_url)
