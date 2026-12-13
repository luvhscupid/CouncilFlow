# Example packs (outside the CouncilFlow core)

The core ships no third-party skills. These folders show the extension points; nothing here is loaded unless your
skills profile names it.

- `tdd-worker/`: a replaceable Worker implementation (`03-skills-and-installer.md` §4b) with a sidecar that declares an
  evidence key. To use it, add to your profile:
  `"worker": {"implementation": "tdd-worker", "implementation_path": "<path to this folder>", "skills": [{"id": "tdd-worker", "required": true}]}`
  and copy or link the folder into a skills directory so `tdd-worker` is discovered.
