"""Save this job's name and step outcomes (env JOBNAME, STEPS = toJSON(steps)) to
qual-steps/steps.json for the summary job."""
import json
import os

os.makedirs("qual-steps", exist_ok=True)
data = {"job": os.environ["JOBNAME"], "steps": json.loads(os.environ.get("STEPS") or "{}")}
with open(os.path.join("qual-steps", "steps.json"), "w") as f:
    json.dump(data, f, indent=1)
print(json.dumps(data, indent=1))
