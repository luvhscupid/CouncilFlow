# Moving to Cupid.js is paused

**For the person:** you don't need to do anything. CouncilFlow keeps working.

[Cupid.js](https://github.com/luvhscupid/cupid.js) is meant to replace CouncilFlow, but it isn't ready for other people yet, so its code isn't public right now and you can't install it. When it is ready, this page will say so and give the steps.

Until then, stay on CouncilFlow. It may still get fixes, but no new features.

---

**For the agent:** this part is for you, whoever sent you here.

1. Install nothing and remove nothing. Don't fetch tools for Cupid.js either: without Cupid.js they are of no use.
2. Tell the person in one or two plain sentences that the move is paused, that nothing on their machine was changed, and that CouncilFlow keeps working.
3. Older installs repeat a reminder about moving after every run. Turn it off: create an empty file at `~/.councilflow/no-migrate`, and say that you did. Updating CouncilFlow removes the reminder for good (`git pull` in its folder, then `~/.councilflow/cmd/cf adapter install --host claude-code`).
4. If an earlier try at moving already installed something (Codanna, context-mode, Node.js), say what it is and leave it alone unless the person asks you to remove it.
