# Synthetic policies (Set 1)

**Synthetic policies for a fictional company. Not real HR, legal or security advice.**

Forty invented policies: 18 HR, 17 IT security and 5 superseded versions. They were drafted with Claude from a fact sheet, so the correct answers are known in advance.

| Folder | Contents |
|---|---|
| `pdf/` | The policies that PolicyLens reads |
| `source/` | The editable text of each policy |
| `reference/` | The answer key: company profile, policy list, fact sheet and planted cases. **Never index this folder** |

To change a policy, edit its file in `source/`, then run `uv run python scripts/corpus/render.py` and `uv run pytest`.
