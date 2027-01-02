# Changelog

Stable from 1.0.0: what 1.0 keeps fixed until 2.0 is on [the stability page](docs/stability.md). On PyPI from 1.0.1
(`bio-steward`). Versions follow semantic versioning.

## 1.8.1 (2027-01-01): the public pages say what Steward does today

Only pages, help texts and pictures changed. Commands, rules, settings and results are those of 1.8.0.

- The PyPI page, the user guide, the recipes, the extension's README and the text that Zenodo shows now describe finding a paper's numbers again, your own question,
 signing with a passkey on a phone or a Mac, and long jobs on Google Colab.
- "Works with" said that Steward does not run analyses or fetch data. It has done both, within limits, and the page now says where the border is.
- The VS Code guide, help and pictures use the names of the sidebar: Preflight and Clearances, and also the RTC Board and the Hangar.
- The examples for the GitHub Action and pre-commit named versions 0.20.6 and 0.16.0; they name this release. The CI guide installs from PyPI and
 asks for no token.
- Steward Cuts for the Claude directory linked to a privacy page and a guide that were not there; both links now lead to this repository.

### Upgrade notes
- Nothing to do in a project. From a version before 1.8.0, read the notes of 1.8.0 too.

## 1.8.0 (2026-12-31): find a paper's numbers again, see what is new before you sign, and learn from incidents

### Find a paper's numbers again
- `steward study from-paper`, `claims`, `plan --fix`, `go` and `page`: list a paper's numbers with their sentences, fix the plan, run every setting with a tested recipe, and get one page with each number beside the one
 found and a verdict ([guide](docs/guides/reproduce-a-paper.md)). `steward study results` takes in numbers of your own analysis instead.
- Three recipes, in Python: expression arrays (SAM, Mann-Whitney or a plain Z), read counts (PyDESeq2) and pathways (GSEApy). `steward recipes` lists, shows, installs, tests and removes them. Steward's own dependencies stay two; a recipe's
 packages are downloaded only after a yes, into a folder of their own.
- `steward study go ID --r`: DESeq2 in R as a second check for read counts. It shows three ways, and the person chooses: the R that is on the computer, a separate R that Steward downloads after a yes, or a Google Colab machine.
 R is not part of Steward. The page shows both programs side by side.
- A number that is not in its sentence, or a sentence that is not in the paper, is refused. Results are refused without a fixed plan, or when a setting or the control is missing.
- `steward study from-question`: write beforehand what yes, no and "the data cannot say" would mean, run every setting, and let a fixed rule decide ([guide](docs/guides/answer-a-question.md)). `study samples` shows who is in
 each group, so that you can look; `study draft` writes a text whose numbers come from the results.
- `steward study what-if ID SETTING=VALUE`: what another cut-off or method would change, without changing the verdict.
- **Which tumour is it?** For mouse tumour data named MC38, `study = "GSE…"` at an input looks up which of the four tumours of that name it is, before the plan is fixed. Two different ones stop the plan until you say why.
- **Each donor compared with themselves** (`rnaseq-counts` 0.2, Python and R): name the donor of each sample in the plan (`donors.D1 = ["s1", "s2"]`). Samples that do not pair are refused, and the control exchanges treated and untreated within half of the donors.
- `steward study files FOLDER`: pairs, copies, empty or mixed read files, and damage in the first 256 KB of each, in seconds. Both use code and a table borrowed from [LineOrigin](https://github.com/MuizZer07/LineOrigin), of the same owner; nothing goes over the network.
- R-75 reports a list that changed after the plan, and results that no plan came before. Studies without such a list are checked as before.

### The Hangar: find the tool that you forgot
- `steward hangar` shows which of Steward's 34 tools would help in this project (three at most, each with the file that caused it), which ones are on, and what else there is ([guide](docs/guides/hangar.md)).
- `steward hangar import decisions` and `import paper` take in what you did by hand. They show everything first, and your own file stays as it is.
- `steward hangar on`, `off`, `manual` and `no` (not for me). `steward next` shows the first suggestion in one line; `steward hangar no all` stops that.

### What leaves your computer
- One page lists every way out: what goes, to whom, with which command, and how to switch it off ([What leaves your computer](docs/guides/what-leaves-your-computer.md)). It says plainly that
 `task dispatch` and `sprint` give project text to the agent's company. A test reads our own source and fails on a way out that is not in the list.

### The text you sign for a release says what is new
- Steward writes the first part of every request for `release publish`, `release preview` and `release go-public`: new and changed dependencies, new and changed files that cannot be read, and changes under
 `[release] watch`, with the added lines. It compares with the last release recorded as published, checks that record against your signed approval, and says so when it cannot. A signature on another text is refused, unused.
- A long list is shortened with a count; `steward release plan TAG` shows all of it.
- `[release] unreadable = [...]` (off by default): a release file that the audit cannot read fails R-42 unless one of these patterns names it.

### Sign with one click
- `steward authorize phone link --wait`: you click the link, read, and use Touch ID; the page brings the signature back to Steward on this computer, and the agent goes on. Nobody copies a code there; on a phone the page copies the code by itself after Face ID, if the browser allows it, and you paste it.
 On the computer the page then closes its own tab, if the browser allows it; an iPhone and an iPad did not
 ([guide](docs/guides/sign-on-your-phone.md#on-the-same-computer-nothing-to-copy)). What is checked does not change, and the page shows once more what you signed.
- A third signing page, `sign-3.html`, for the way back. The two older ones have not changed.

### Incident records
- `steward research new incident ID --title … [--report FILE]`: what happened elsewhere, with a source for each fact, what already covers it here, the gaps, and the lessons you decide. R-76 checks that the record is
 complete; a protection that names a rule which is switched off here is reported.
- `[research] incidents = "FOLDER"`: `steward next` lists each report without a record and each lesson without a decision. Nothing is fetched and no job runs.
- `steward research affected ID` looks for the packages, accessions and DOIs of an incident in your lock files, study records, citations, pins and reference snapshots, offline. A miss reads "not found in the records searched".
- A brief for another agent: `steward task template incident-review`.

### Fixed
- `steward … | head -1` no longer ends in "internal error". It ends with exit code 141 (or 120, when Python itself notices it), never 0: a check that was cut short did not pass.

Found when 37 old review findings were read again:
- In a second checkout made with `git worktree add`, an unsigned edit could detach the pinned policy, and the pre-push hook could let a commit without `steward.toml` pass. A pin now counts for every checkout of the repository.
- The project site refuses a protected term in a milestone, or in the ID, kind or title of an exchange item, before it is formatted.
- R-78: two publication dates for one test case are a contradiction, and a date beside an empty one counts as no date. The first one used to win.
- R-77: titles that differ only in Hindi vowels, Thai tones or Japanese voicing marks are no longer equal. Accents still do not decide.
- R-80: a line of a requirements file that is not understood is named. It used to be skipped, so a list could read as empty and pass.

### Upgrade notes
- An older steward calls a record of the kind `incident` invalid, and refuses a `steward.toml` with `[release] watch`, `[release] unreadable` or `[research] incidents`. Upgrade it everywhere the project is used, also its git hooks, first.
- A release request signed with 1.7.0 still verifies, but 1.8.0 does not publish with it: its text does not say what is new. Prepare it again; such a request lives for one hour.
- R-77, R-78 and R-80 can now report a problem that was there before (see Fixed). In a linked worktree, R-33 can fail where it was silent.

## 1.7.0 (2026-12-28): Google Colab, and push checks that fit your git settings

### Google Colab, part A: connect and look
- `steward compute setup colab` lists the steps to connect Google Colab and checks each one it can. It says what Google will ask for before
 you sign in. You sign in yourself, in Google's own program, once per computer. Steward installs nothing and never reads or keeps the sign-in.
- `steward compute status` shows the units you have left, what is being used per hour, and every machine still running. What it could not
 learn is shown as unknown, never as zero. Each problem comes with one next step.
- Off until `steward.toml` has `[compute.colab]`. Its `upload` list names the only files that may leave the computer, and starts empty.
- `setup` and `status` only look: they start, rent and stop nothing.

### Google Colab, part B: a recorded run on a rented machine
- `steward runs add --on colab --machine cpu|T4|L4 --output FILE... -- COMMAND` keeps a run for Colab. A person approves it as usual, and
 `steward run --queue ID` rents the machine, sets it up, runs the job, brings the outputs back, compares their hashes, stops the machine and asks
 Colab to confirm that it is gone.
- **The approval covers** every uploaded file as it is, the command, the machine, the most hours and the most units (usually 8 for a T4 and 2 for a CPU
 machine). An L4, or `--larger-model`, needs a signature each time. Steward never buys units.
- **The job goes on without this computer.** `steward compute resume RUN_ID` takes up a run whose steward process ended.
- **A stop that Colab does not confirm is never silent:** `next`, `runs tonight` and `compute status` repeat it until `steward compute stop RUN_ID` settles
 it. Steward stops only the machine it recorded for that run.
- Files outside `[compute.colab] upload`, private terms, local paths, sealed data, links, and the common kinds of keys are refused before a machine is asked for.
- A run whose machine Google took back is recorded as `lost`, never as a result.
- **Files come back while the job works:** `runs add --keep FILE` copies a file here about every 5 minutes, checked, beside the run. The job has to save its own state.
- **Long jobs work in parts, on one approval:** with `--keep`, steward ends the work on a machine after about 2.5 hours, or notices that Colab took it back, and goes on from the saved state on the
 next one. You approve the number of machines and the hours and units of all together. Never two machines at once, and no further one after a failed job, a stop, or two machines that saved nothing new.
 `steward compute resume` also takes up a run that stopped between two machines. Tried on the real Colab: a six-hour job on three machines, one approval, with a correct result.
- **A note for long runs:** two CPU machines were gone about 3 hours after they started, although 8 hours were approved. `runs add --on colab` says so when a run without `--keep` is estimated at near 3 hours or more.

### Google Colab, part C: here or there
- `steward compute options -- COMMAND` compares this computer and each Colab machine for one job: waiting, set-up, work, units, and a recommendation with its reason. You choose; it
 starts nothing. A part that nobody measured is unknown, and then there is no total.
- **No machine free:** steward asks again at growing intervals until the approval ends. An approval still counts if no machine was rented.
- **A second choice** (`runs add --else here|cpu|T4|L4 --else-after HOURS`) is part of the approval. Without it, a job never moves.
- Before each request and before the second choice, steward reads the approval, your settings and any ground stop again.
- The units of running jobs are set aside for all projects on this computer, so two projects cannot be promised the same ones.
- `steward compute check cpu|T4` rents one machine and releases it at once, to see whether one is free. Only a person can start it.

### Long runs and the work ahead
- `steward run` flags output that is worth a look: the same failure again and again, a step that keeps starting over, steps that get much slower, and a run that ends without an error code but
 reports many failures. The rules work here and on the rented machine. **A flag never stops a run.**
- `steward runs watch RUN_ID` waits quietly until a run ends, says nothing for too long, or raises a flag. One call replaces many looks.
- `steward sprint estimate ID` shows for each task left how long one attempt may take, which coding agent can do it now, and what can run meanwhile. The ranges come from your own finished tasks;
 below five it says "unknown". `task brief` tells the agent the usual size of its tasks.
- The log file of a running job is now up to date at every moment. It lagged behind before.

### A larger model for a batch
- A recipe in [the Colab guide](docs/guides/colab.md): one file that asks a model a batch of prompts through Ollama, here or on Colab, goes on where it stopped,
 saves the model's digest with each answer and compares two models on the same prompts.

### Move or close a study
- `steward study import-record` records where a moved study came from: the source commit, the SHA-256 of every file, and its old freezes and runs as history. They keep their dates and never count as
 freezes of the new repository. `steward study import-check` names every file that is missing, changed, hidden or not in git.
- `steward study deletion-list` lists path, size and SHA-256 of what a closed study may delete, and refuses what another study, a frozen set or a committed result still names. It deletes nothing.
- Files that git leaves out because of ignore rules, your own global rules included, are named by `init`, `freeze`, `frozen record`, `study import-check` and the push hook.
- New guide: [Move or close a study](docs/guides/move-or-close-a-study.md).

### Approve runs with your passkey
- `steward runs approve RUN-001 RUN-002` writes the request itself and names the signing link first, the terminal second. At a terminal, `--sign` gives the link.
- **One signature can cover several runs;** each may start once. A run that changes afterwards does not start. An L4 or a larger model always needs a signature of its own.
- The signed facts list every run with its machine, hours and units. Steward refuses a signature whose text is not the one it writes itself.
- **Read again at each start:** the signed tag decides, not what the queue file says about it. Each signed start is also recorded in your own folder, so an
 older copy of the queue or a second checkout does not start a run twice. This also covers signatures made with 1.6.0.
- An update that changes the request text ends approvals signed before it (they last 24 hours at most): approve again.
- `authorize receive` prints the next command. A project without signers names the missing steps in the order that works, and offers the passkey you already have.

### Fixed
- `steward authorize keys` lists the keys that steward trusts, from your pin, as `authorize verify` and R-33 do. It read `[policy] baseline` before, and could show no key at all.
 It names the source and the commit, adds the fingerprints, and says when there is no signers file.
- Since 1.6.0, a push was refused when certificate checks were off for another host only, for example your company's server, or when
 `http.curloptResolve` named another host. A setting whose address names another host no longer stops a push.
- A git setting for one folder or branch only (`includeIf`) could stop a push after its signature was used, and stop `release go-public`
 after it had renamed and created repositories. The checks that need no network now run in the staging folder and on the branch of the push,
 before the signature is used. A staging clone with another origin, another branch or settings of its own is found at the same time. A
 refusal by the server can still come after the signature was used.
- **Only the release's own tag is pushed.** With `push.followTags = true` in your git settings, a release also sent other annotated tags of the staging folder, such as
 a withdrawn release. Signed-push and push-option settings no longer change a release push either.
- A file with a line-ending rule in `.gitattributes` (`eol=crlf`) passed the dry run and stopped the release after its signature was used. The export now has the exact
 bytes that git holds. `export-ignore` still keeps files back.
- The release commit and tag are built once before the signature is used, so an export equal to the last release, a tag built earlier from other files, or a locked
 staging folder is found in time. A release that failed before any push is recorded as `failed`, not `unknown`.
- Two publications of one project at the same time could change the same staging folder. The second one now stops before its signature is used.
- A wrong `[publish] branch` left a half-made staging folder. The name is now checked first. In a staging folder with a damaged `.git`, git could
 work in the project's own repository; steward now refuses it.
- A staging folder that is on no branch (a detached HEAD) is found before the signature is used, and the command that steward suggests has the
 full path and is quoted.
- The destination is checked once more right before a release is pushed, on the branch that is then checked out.
- A git configuration that cannot be read stops a push with a plain message.

### Upgrade notes
- The `video` extra now also accepts Steward Cuts 0.2, which is not out yet.
- An older steward refuses a `steward.toml` that has `[compute.colab]`. Upgrade it everywhere the project is used, also its git hooks, before you add the section.
- After you change `[publish] branch`, the first push names the one command that switches your staging clone to it.

## 1.6.0 (2026-12-23): sign with what is in your hand

### Passkey first
- When this project trusts your passkey, Steward names the signing link first and the terminal second, everywhere it asks for
 a signature: `authorize prepare` and `pending`, `next`, notifications, milestones, sprints, R-33 and the approval card in
 VS Code. The link itself is printed only by `authorize phone link`, because it holds the whole request.
- `steward authorize phone add --existing` uses the passkey you already have in another project you pinned. No new key is
 made. It lists the keys and the projects that use them, and you name one. The signed `policy.change` and the pin still decide.
- `authorize pending --format json` has `passkey`: `trusted`, `elsewhere` or `none`.

### Release with less of the computer
- **`release preview --push` now always needs your signature**, a single-use `release.preview` clearance, also at a terminal,
 where a program could type the branch name for you. It fits one commit, one scanned tree, one remote and one branch, runs
 without a terminal, and cannot publish a release.
- `steward release plan TAG` lists the steps of a release in order and what each waits for. It reads only.
- The signing page of 1.4.0 is unchanged. Requests for the new action open `sign-2.html` on the same site.

- **Security:** a preview push could send another repository than the scanned export when `GIT_DIR` was set, as a git hook does,
 and could follow a URL rewrite to another address. Since 1.3.0. Every push now ignores variables that name another
 repository, sends the one commit it checked, and goes only to `[publish] remote`.
- `release preview` refuses website and release branches such as `gh-pages`, `stable` and `production`.

### Exchange
- `steward exchange respond ID --correct RSP-ID --note TEXT` corrects a response you sent, also for a finished item. The old
 response and the state stay.
- `respond ID verified` names the step that is still needed.
- `exchange announce` also reads `development/exchange-delivered.toml`, for delivered items that a public changelog cannot name.
- An item its sender closed is no longer reported as not received.

### Smaller fixes
- `steward check` groups many skipped files into one line for each reason; the JSON lists every file as before.
- `steward storage projects` shows the projects this computer knows, and `--forget-missing` removes entries whose folder is gone.
- The list of projects on this computer is no longer replaced when it cannot be read, and a path with an emoji no longer
 damages it.

### Upgrade notes
- `release preview --push` needs `[policy]` and a pinned signer, as `release publish --push` does. The first run prints the request to sign.
- If you host your own signing page, replace it with `sign-2.html` before you sign a preview.

## 1.5.0 (2026-12-23): short videos from an idea

### Short research videos
- `steward init --video NAME` scaffolds a plan in `videos/NAME/video.toml` and a `[video.NAME]` table. The plan lists the
 scenes, the claims with their sources, the resources for viewers, the disclosures and the files you will render.
- `steward video plan [NAME]` shows what the plan still needs, the claim ceiling of the research stage and the scene
 times (`--format json`: `steward.video_plan/0.1`).
- R-16 `video.plan_valid`: the plan passes its schema, scenes are in order and end in time, a quiz leaves enough time to
 think, and claim references and resources are consistent. A PASS does not say that the plan is good or that the
 video follows it.
- R-17 `video.claims`: a person confirmed the research stage; each scene names its claims or says why it has none; each
 claim has a source that exists and a status that the stage or the evidence allows; no current validation record
 contradicts it. Somebody else's result is marked `origin = "cited"` and needs a citation.
- R-18 `video.values`: numbers in a script carry a marker. `{v:auroc|ninety-one percent}` takes the number from your
 results and checks that the spoken words say the same number; `{i:14|fourteen}` is invented and only allowed in a
 scene that says so; `{n:3|three}` is a plain count, listed for a person. A number with no marker stops a final video.
 `steward video values [NAME]` lists them all, and `--write` saves `values.json`. Number words are read in English.
- R-19 `video.labels`: a scene with an illustration, invented data, a prediction, a hypothetical or fiction declares an
 on-screen label. A missing label stops a final video; in a draft it is unfinished.
- R-20 `video.disclosure`: each disclosure question in the plan is answered (the platform's question on altered content,
 AI voice, AI visuals, your own interest), and each disclosure in use is in the description.
 `steward video package [NAME] --write` drafts the description with sources, resources and disclosures, an end-screen
 list, and a claim-to-source list for your reviewer. It never replaces a file you edited.
- R-30 `video.captions`: an SRT or WebVTT file parses, is in time order, ends within the video and has the script's words.
 A different number, or a missing "not", fails; other different words are listed.
- R-97 `video.media`: each finished file is the one that was measured, matches the plan (size, frame rate, length, audio,
 loudness), and its script, values and captions have not changed since. `steward video measure [NAME]` records this
 with the FFmpeg on your computer; Steward does not include FFmpeg, and no check starts it. The record says which
 inputs were current, not that the renderer used them.
- R-98 `video.review`: a person watched each finished file and answered seven questions, from scientific accuracy to
 asset rights. `steward video review [NAME]` adds a blank entry. After you watched a file, your agent can write down what
 you said (`--reviewer`, `--words`, `--answer`): only the questions you answered, and marked as written by an agent. When the file, script,
 values, captions, description or claims change, the answers that rest on them lapse. The record is not signed.
- `steward video status` shows two separate answers for each video, the checks and the human review. Only when both allow
 it does it say "ready for your decision to publish".
- A full check of a project without a video does not run or mention these rules.
- **A video's folder is private.** `steward release publish` leaves it out, and the release audit refuses an archive that holds
 it. A video plan or record found anywhere else refuses the publish too. `[publish] video_public` names the files
 that may be published, for example a synthetic example.
- **Steward Cuts**, part of Bio-STEWARD: the optional video maker, a package of its own: `uv tool install --with-executables-from bio-steward-cuts "bio-steward[video]"`. You give your agent an idea and
 say yes to the script; `steward-cuts make` produces the finished short on your computer, in 9:16 and 16:9: voice
 (Kokoro-82M), animation, captions timed to the voice, countdowns and sound. Nothing is made before the yes, and a changed
 word, claim, link or number asks again. A picture on which an approved text or label cannot be read is refused. The built-in cards write only words that are in the plan. FFmpeg and espeak-ng are
 separate programs that you install. English only; tested on macOS.
- **Steward Cuts in the desktop apps.** A small MCP server (`steward-cuts mcp`, seven tools) with one light skill, packaged for the
 Claude desktop app, Claude Code and Cowork, and for ChatGPT desktop and Codex. It works without a Steward project. An app can
 write drawings as shapes, not as code. A chat in a browser cannot use it. The packages `steward-cuts.mcpb` and `steward-cuts-skill.zip`
 are attached to the GitHub Release.
- **Stories, cases and descriptions.** `content = "general"` in a plan: no research stage; a stated fact still names a source, which
 may be a web address. `steward-cuts new NAME --kind story` starts one.
- **Video ideas.** With the video kit installed, your agent offers a short-video idea when a result, finding or study is
 surprising: informative, quiz, interactive, what-if, story, myth-check or comparison. `steward video idea` and
 `steward video ideas` keep a private list, each idea with the evidence it rests on. A dropped idea is not offered again.
- **Four skills** in a new `video` kit: `video-ideas`, `video-planning`, `steward-cuts` and `video-review`.
 `steward init --video NAME --skills DIR` copies them. An agent never confirms the research stage, never says yes to a
 script and never answers the review for you.
- **A [quick start](docs/quickstart-video.md), a [guide](docs/guides/video.md) and a [synthetic example](examples/synthetic-video/README.md)**
 with seven one-line edits, each caught by its own rule.
- The kit itself plans and checks. Only Steward Cuts makes a video, on your computer. Nothing uploads one.

### Fixed
- `steward check talk` reported R-23 INCOMPLETE for a "validated" claim whose confirmatory contract exists, while the
 full check passed it. The talk check now reads the contracts too.

### Upgrade notes (from 1.4.x)
- Nothing changes for a project without a `[video]` table: the same rules, counts and gate as before.
- `videos/ideas.toml` is now a private file in every project: a file with that name is left out of releases.
- To start: `steward init --video NAME`. It needs `schema = "steward.toml/0.2"` in `steward.toml`. A `[video.NAME]` table
 adds its rules to the default gate, which is not eligible until the video is measured and reviewed. A project that lists
 its rules under `[gates.default]` keeps that list.
- Older versions of Steward refuse a `steward.toml` with a `[video]` table. Upgrade every machine and CI job first.
- `steward video measure` needs FFmpeg on your computer. No other command does.

## 1.4.1 (2026-12-22): a video on the front pages

- The README, the user guide, the PyPI page and the extension's page show a 1-minute video,
 [Your AI Agent Made 3 Mistakes. Can You Spot Them?](https://youtu.be/mqwIC_NfBwI), and link the YouTube channel
 [Artificially Scientific](https://www.youtube.com/@ArtificiallyScientific).
- No command, rule, schema or setting changed.

### Upgrade notes (from 1.4.0)
- Nothing to do, and upgrading is optional. To upgrade: `uv tool upgrade bio-steward` or `pipx upgrade bio-steward`.
 From 1.3 or earlier, read the 1.4.0 upgrade notes below.

## 1.4.0 (2026-12-22): sign on your phone, overnight runs, checks that finish

### Sign on your phone (new)
- **A signature no longer needs the computer.** `steward authorize phone add` adds a passkey from an iPhone to the
 project's signers. `steward authorize phone link` prints a link for a waiting request. The page shows exactly what
 you sign, Face ID signs it, and `steward authorize receive CODE` checks the code and stores an ordinary signed tag.
- It works for every signed action. Nothing goes to a server: the request is in the part of the link that browsers do
 not send, and the page is one static file that you can compare with `steward authorize phone check`.
- A phone signature counts only with Face ID (or the passcode), from the page named in the key. A policy change signed
 on the phone must name each signing key it adds (R-33). Tested on an iPhone and a Mac; a passkey
 that syncs to your other devices signs there too.
- In VS Code, each approval card has **Sign with passkey** next to **Sign in terminal**: it opens the signing page in
 your browser, or copies the link for another device, and takes the code back.
 Guide: [Sign on your phone](docs/guides/sign-on-your-phone.md).

### Overnight runs (new)
- `steward runs add | list | tonight | approve | ready | done | drop`: keep a long run for later, see what is ready and
 what fits side by side, approve what you want. `steward run --queue ID` starts only what a person approved, once,
 within 24 hours. The approval covers the command, the folder and the content of
 every file the command names; for a runbook, only a command written in it can start. Signed action:
 `run.approve`.
- `steward runs estimate` compares an estimate with what earlier runs like it took.
- `steward run` lists the files a command names and that you did not declare. `--infer-inputs` records them, marked as
 inferred.
- The debrief shows token figures from the agents' logs.
 Guide: [Overnight runs](docs/guides/overnight-runs.md).

### Frozen files and signed closings
- **Frozen files that a commit cannot carry** (git-ignored or outside git) are compared where they are: in the push
 check, in linked worktrees and in declared sets. A file that was deleted from the commit still fails.
- `steward integrity replace` records a new version of an uncited set. `steward integrity retire` closes a confirmatory
 set with a signature (`freeze.retire`). Claims are judged by the freeze that was live when their runs started.
- A hand-written freeze, replacement or closing in the ledger is checked against its signature and the citations of
 that time (R-38).

### Checks that finish
- One read of the tree serves every pin, and a signature is verified once per check. `steward check --timings` shows
 where the time goes.
- R-61 also finds conflict markers in tracked and staged files.
- `steward exchange pull` treats the worktrees of one repository as one peer and reads each outbox in one batch.
- Token reports leave out Codex sessions that belong to other projects.

### Extension
- **Tonight**: ready runs with their total time, and a click to approve them in a terminal. **Why was my push refused?**: one row in Today with the cause; it
 leaves after a push that passes.
- 18 views instead of 21: Trend is in Tokens, milestones and drift are in Timeline, past sprints are in Work. The old
 commands still work.
- `bioSteward.agents.mcpServer` (off by default) offers the read-only record server to the editor's agents.

### Security review
- Three independent reviews of the new code. Signer lines, signing requests and queue approvals are read strictly, and
 expiry and revocation are checked again when a run starts.

### Upgrade notes (from 1.3.x)
- **Update the command-line tool from PyPI** (`bio-steward`): `uv tool upgrade bio-steward` or
 `pipx upgrade bio-steward`. Then `steward --version` prints `steward 1.4.0`. Update the VS Code extension from the
 Marketplace. Tonight and the refused-push row need `bio-steward` 1.4.0.
- **Run a full check after upgrading.** R-61 now also reads staged files, and R-38 looks again at replaced and closed
 frozen sets, so a hand-edited integrity ledger can fail where it passed.
- **Before you add a phone key, upgrade every machine that verifies your signatures.** Older versions accept a phone
 key without checking that Face ID was used.
- Nothing changes for a project that uses neither the run queue nor a phone key. The queue file appears with the
 first `steward runs add`.

### Known limits in 1.4.0
- An approval given at a terminal is a record, not a signature: a program that writes the queue file by hand can
 imitate one. Use a signature where that matters.
- Sealed datasets (R-36) with files that git ignores are not yet compared where they are in the push check.
- An approval does not cover files that a program finds by itself (imports, `python -m`).
- File names that are not UTF-8 cannot be frozen.

## 1.3.0 (2026-12-18): unattended sprints, Resource Traffic Control, signed release clearance

### Onboarding, cockpit and planning notes
- The cockpit gains the read-only RTC board, GO/NO-GO preflight wording, research story and researcher debrief pages. PDF zoom reuses the document's page placeholders and observer.
- `steward exchange respond ID --note-only --note TEXT` records a planning response without moving a request through verification or acceptance. Reference adoption and superseded pins appear in `steward next`.
- `researcher limited` records a human's limited availability. Task board history is read in one batch and adoption audit groups exchange records once.
- Guides cover installation failures, adopting and removing integration, and enforceable boundaries.

### Release clearance, adoption and document quality (H3, H4, C12–C14)
- Mirror push and go-public apply require a pinned, owner-signed plan in every terminal mode. The plan binds the source commit, export digest, destination and operation steps. The trusted executor keeps the signing boundary and persistent consumption record.
- Offline `steward adoption explain` and `adoption status` read the bundled capability registry and selected local evidence. An explicit share preview contains only allowlisted usage fields.
- R-95 figure quality and R-96 research draft, and `steward paper figures --check`, add deterministic document quality checks and the living draft template. Figure and presentation skills include the default standards. The optional Poppler executables are external dependencies for measurements.
- R-37 reuses sealed dataset file hashes during one check; focused rule checks evaluate required dependencies. Long checks report progress and accept a time budget (`--max-seconds`, `[check] max_seconds`). A timed-out check is INCOMPLETE. R-42 detects restricted loose distribution files even without an archive.
- See [the guide](docs/guides/sprint8-checks.md).

### Independent review fixes (sprints 8–10)
- **Release clearance.** The owner trust pin and a second record of each used clearance live in the executor
 account's own config folder (`~/.config/steward`, found from the account, never from `STEWARD_CONFIG_HOME` or
 `XDG_CONFIG_HOME`), so neither an environment variable nor rolling back the repository ledger can unlock a release.
 go-public runs its preflight before the clearance is reserved. A refusal before any side effect is recorded as
 `failed`. The executor must run as a principal separate from the agent ([publish guide](docs/guides/publish.md)).
- **Checks.** A check no longer exits 70 when the process already runs an interval timer. A time budget that cannot
 be honoured (Windows, or off the main thread) is a usage error for `--max-seconds` and a warning for
 `[check] max_seconds`. A focused `--rule R-67` gives the full check's verdict, and a test compares every focused rule
 with the full check. `--area` with `--rule` merges the areas again. A 1.x paper named `research_draft` still works.
 A time-budget stop is the documented `steward.error/0.1` code `incomplete` (exit 2).
- **Figures and drafts.** R-95 reads `scale=` and `height=` placements, needs two or more panel letters, and accepts
 the caption forms `(A)`, `panel A`, `A–C`; a non-UTF-8 document is UNKNOWN, not a crash. R-96.version is a
 pre-commit check (documented).
- **Cockpit.** Task times read in one batch include merge commits and projects in a subfolder of the repository. A
 withdrawn or superseded reference notice leaves `steward next`. The decision record's default next step is marked
 `"by": "steward default"`, matching its schema.
- **Extension.** The RTC board refreshes when the CLI is found or the workspace is trusted. Story and debrief show the
 CLI's own message. "Where it went" lists only files inside the selected project.

### Known issues in 1.3.0
- Codex keeps its sessions in one folder for every project, and `steward tokens report` and `tokens profile` count
 them for whichever project is selected (the report labels this "shared across projects"); the profile's file
 shares can include other projects' Codex activity.
- `steward authorize pin` follows `XDG_CONFIG_HOME` / `STEWARD_CONFIG_HOME`, while the release check reads the
 account's own config folder: pin with neither variable set (the check refuses, naming the folder it reads).

### Unattended sprints (H5 – H8): leave a sprint running, safely
- **`steward researcher status | away --until | overnight --sprint | available | pause`**: where the researcher is,
 per project (`.steward/availability.json`, not committed) with a machine-wide default (`--machine`) kept beside
 the blackouts record. Only a person at a terminal sets it; an agent is refused. At `until` the state reads
 **overdue** (expected back, not confirmed): nothing is widened, and only `researcher available` ends the absence.
 Changes are appended to the ledger of every open sprint. `--format json` (`steward.researcher_status/0.1`).
- **`researcher pause`** is a **ground stop for this project's dispatcher**: tasks hold, running ones finish; the
 machine-wide `steward rtc ground-stop` is unchanged.
- **The execution envelope** `[sprint.unattended]` (`approved_by`, `max_hours`, `retry_limit`, `stop_when`,
 `human_decisions = queue | stop`, `allow`) and profiles `[unattended.profiles.NAME]`. An envelope that names
 signing, waivers, amendments, scope, frozen edits or releases is refused when read. `researcher overnight` records
 the approval with the envelope's SHA-256; automatic retries apply only while it stands. An agent's `sprint add` is
 refused while the researcher is away or overnight. `stop_when = ["no-eligible-work"]` ends the dispatcher after it
 writes its decisions.
- **The decision inbox**: a decision that waits for the researcher is a record in
 `.steward/sprints/<id>/decisions.jsonl` (class, reason, options with consequences, evidence, blocks, continues,
 authorization), answered only with existing sprint commands. `steward next` shows one row per sprint, "N decisions
 wait in sprint X", expanded. `steward researcher decisions` (`steward.researcher_decisions/0.1`). Notifications keep
 their kinds.
- **`steward researcher debrief`** (the morning briefing; `briefing` is kept as its name too): one sentence,
 decisions critical first, each task's state, checks and merge, resource events, tokens where recorded, risks, and
 **the night's story**, each fact with its source. Built from records only; it never says a sprint succeeded
 (`steward.researcher_debrief/0.1`). Guide: [Unattended sprints](docs/guides/unattended-sprints.md).

### Shared reference snapshots (H1, H2; consumer request C4)
- **Record `steward.reference_snapshot/1`** (`references/<id>.toml` in the registry project): files by SHA-256 and
 size, sources with licence, terms and `redistribute = yes | no | unknown`, and `[[location]]` outside git. The
 **content ID** hashes the sorted file list only, so the same bytes get the same ID wherever they were fetched.
- **`steward references snapshot DIR --id ID --reference NAME [--store DIR]`** hashes the files, writes the record
 and copies the files into a content-addressed store outside the project. No default store: `--store` is asked
 once and recorded in `[[location]]`; off a terminal the command refuses without it. **`references verify ID`**,
 **`references status`**, **`references pin ID --from FILE|ITEM`** (the record copy, from a file or a notice).
- **`[references]`** in `steward.toml`: `uses` (one snapshot per reference, or named roles such as `current` and
 `previous`), `paths` per role, `frozen` roles, `dir` for the record copies.
- **Rule R-92 `references.snapshots`:** each role's folder holds exactly the snapshot's files; a changed or extra
 file is FAIL (naming the file and both hashes), a missing one INCOMPLETE. **Rule R-93 `references.current`**
 (advisory): a superseded pin is INCOMPLETE until re-pinned or declined with a reason; a frozen role is exempt.
- **`steward references supersede OLD NEW`** writes `superseded_by` and files one **reference notice** (new kind
 `reference`, ID infix `REF`, the release-notice states) per `[exchange] consumers`. `exchange respond ID adopted`
 is accepted only when `uses` names the new snapshot and R-92 passes; `declined` with a reason clears R-93. The
 notices are listed by `steward next` and `steward notifications`. Existing kinds, states and JSON are unchanged.
- **Release audit and R-42** refuse a `dist/` file or archive member whose hash is a file of a snapshot that is not
 redistributable (`no` or `unknown`), with code `reference_not_redistributable`. A derived file is not detected.
 Guide: [Share reference snapshots](docs/guides/reference-snapshots.md).

### The storyteller (C9): a living, plain-language STORY.md
- **`steward story`** lists the facts the records hold (version, changelog, runs, findings, exchange, decisions,
 contracts and gates), each with its source; `--for newcomer | paper | talk | report` selects sections;
 `--format json` (`steward.story/0.1`). It never prints a fact without a source.
- **`steward story template [--write]`**: the nine sections at `[story] path` (default `development/STORY.md`).
 **`story check`**: missing sections, no signature, a factual line without a link, a number not in its linked
 record. **`story stamp`**: the SHA-256 of every linked file. **`story page --output FILE`**: one self-contained HTML
 page, only on request.
- **Rule R-94 `story.current`** (advisory): INCOMPLETE when a stamped source changed, never FAIL.
- **Skill `storyteller`** in a new `story` kit (`steward init --kits core,story`). Guide:
 [Tell the project's story](docs/guides/storyteller.md).

### Clearances, Preflight and the flight recorder (aviation words, display only)
- **Exchange states in plain words:** `exchange status` shows Filed, Acknowledged, **Assigned** (a task names the
 item), Verified, **Go-ahead** (accepted), **Holding** (deferred), Declined, **Delivered** (shipped), Adopted.
 `--format json`, the ledger and every peer keep the `steward.exchange/1` states.
- **`steward exchange readback ID --verify TEXT...`**: the receiver restates each Verify line in its own words, as a
 response that changes no state; the sender's `exchange status` shows `[read back 3/3]`, or a mismatch when the
 request changed after it was read back. See [Readback](docs/guides/multi-project.md#readback-13).
- **`steward preflight`**: `check --summary`, then one GO or NO-GO line naming the first result that blocks the gate.
 Gate lines end with `· GO` or `· NO-GO`; `release readiness` has a GO / NO-GO line. JSON and exit codes unchanged.
- The run ledger is called the **flight recorder** in the docs, and `session close` names the handoff the **relief
 briefing**.

### Resource Traffic Control (RTC) (design: development/design/DESIGN_rtc_1.3.md)
- **`steward rtc status`** (`steward.rtc_status/0.1`): the run slots of this machine as an air traffic board, each
 word paired with a plain one: jobs **cleared (running)** with their project, run and estimate; jobs **holding
 (queued)** in order with an **expected start**; stale records; coworker blackouts as **NOTAM (blackout)**; a
 **ground stop**; **traffic advisories (file overlap)** between parallel sprint tasks. Read-only: it never takes a
 slot's lock. See [Resource Traffic Control](docs/guides/rtc.md).
- **A first-come queue for slots:** `steward run --slot NAME --wait` now waits in arrival order and says its place;
 a run without `--wait` no longer takes a slot ahead of queued jobs. Each holder writes a record beside its slot.
- **`steward rtc ground-stop` and `steward rtc resume`**: a person pauses every new run, sprint attempt and coworker
 launch on the machine, in every project; running jobs continue; lifted only by a person (both need a terminal).
- **`steward rtc release NAME[.I]`**: clears records whose holder has ended; a slot held by a running job is released
 by stopping that run, by a person at a terminal who confirms.
- **The `resource-traffic-control` skill** (`[manage]` kit, outside the always-loaded core budget).
- Nothing renamed: `[run] slots`, `slots_dir`, `[sprint] watchdog`, recorded states and JSON keys are unchanged.

### Token tools, opt-in (design: development/design/DESIGN_token_optimization_v1.3.md; stripped per its §6.4 decision)
- **`steward tokens profile`** (T1; `steward.tokens_profile/0.1`): where an agent's context went, from the same local
 logs as `tokens report`: tool output by category (reading files, searching, listing, git, tests and builds, steward,
 editing, web, other), by tool and command family, the files read most, files read again without an edit between,
 wide searches and the largest results. Sizes only, never content or full command lines; tokens only from the
 providers' own counts. `--task`, `--since`, `--format text|json|svg`. See
 [Where the tokens went](docs/guides/tokens.md#where-the-tokens-went-13).
- **`steward outline PATH...`** (T2; `steward.outline/0.1`): a file's classes and functions, Markdown sections, TOML
 tables or JSON keys with line ranges, for reading one part of a large file (`--find NAME` across tracked files).
 Exact for Python, Markdown, TOML and JSON; labelled approximate for YAML, TypeScript, JavaScript, R and shell.
 Standard library only, read-only. See [Outline a file](docs/guides/outline.md).
- **Compact lists** (T3): `sprint list --summary`, `notifications --summary` and `timeline --summary` keep every item
 that needs action and count the rest. `next --brief` opens with a count per section, and `next` no longer cuts
 "Waiting on you", the milestone blockers or the handoff's next steps ("and N more" is gone for action items).
- **`tokens trend`** (T5): `--by week|month|model|session`; a cache share (cached input / all input); tokens per
 accepted task (sprint tasks accepted after review), with the previous period's figure and the change, as a two-line
 headline in text, JSON (`headline`) and SVG. `tokens report` gains the cache share.
- **Shorter routine output:** `next --brief` names only the sections with something in them (`Open: nothing
 waiting, nothing to tidy` when nothing is). `check --summary` leaves out the Coverage line and the generic Details
 line when its output is not a terminal, but still names a report written with `--output`. A passing pre-commit
 hook prints one line, and a refused push keeps each blocking rule's `next:` command. The AGENTS.md block now states
 the coverage itself.
- **Smaller always-loaded text** (T6): the core skill descriptions 320 -> 290 words, the AGENTS.md block 115 -> 100.
- **`using-steward`** (T7): the RTK paragraph of 1.2.0 is removed. The "read less, verify the same" guidance was
 trialled and is **not shipped**: the token trial's pre-registered savings gate failed, so the agent-facing token
 guidance and every savings claim were stripped. The tools above stay; they add nothing unless called. The language
 lint still flags advice to condense evidence.
- **Measured, not claimed:** in 144 pre-registered runs (6 per arm per task, every run verified, quality and
 evidence gates passed) the 1.3 guidance used about as many tokens per verified task as 1.2.0: Claude Code O/C 0.998,
 Antigravity 1.020, against a ship bar of 0.85. The stripped build was measured the same way (Claude Code O/C 1.045 on
 a short run, judged noise). Record: `development/assessment/2026-12-07-token-decision-final.json`.

### Added
- **Undecided licence for internal projects:** `[licence] declared = "NOASSERTION"` with `distribution = "internal"`
 makes R-79 report `NOT_APPLICABLE` without checking `LICENSE` or `CITATION.cff`; setting `distribution` to
 `"network"` or `"public"`, or running `steward release audit` or the release licence gate, still fails until a
 licence is chosen.

### Removed
- The optional RTK guidance added to `using-steward` in 1.2.0 (not listed in the 1.2.0 notes). Its job is now built in.

### Publishing and CI
- **`steward release preview [REF]`**: any commit's public export through the same scans as a release (changelog ID
 redaction, term and local-path scans, the licence gate), with `--out DIR` to test it as a fresh clone would. `--push`
 sends it, as one commit with no history and no tag, to a non-release branch of the public repository (default
 `ci-preview`) for a CI run; a person confirms it at a terminal. Release branches, `main` and version-like names are
 refused.
- **The Marketplace by hand upload**: `publish-marketplace` runs only when the repository variable
 `MARKETPLACE_AUTOMATED` is `true`; PyPI and Open VSX stay automated. A new **Verify listings** workflow (run by hand)
 fails unless PyPI, Open VSX and the Marketplace all show the expected versions. Steps in
 [Publish stable releases](docs/guides/publish.md#bio-steward-release-day-checklist).
- The workflows' actions run on Node 24 (checkout 7, setup-python 7, setup-node 7, upload-artifact 7,
 download-artifact 8, setup-uv 10, Azure login 3), each still pinned by commit.

### Hooks: what the commit and push hooks see and decide (design: development/design/DESIGN_hooks_1.3.md)
- **The pre-push check reads your private term lists**. A private list kept out of Git (such as
 `.steward/private/denylist.txt`) was missing from the staged copy the hook checks, so R-07 was UNKNOWN and every
 push was refused. The staged check now reads it from the checkout you push from (read-only; a list the commit
 carries still wins; public lists are always the commit's own). A refused push lists where each finding is, with
 list:line for a term, never the term.
- **pre-commit refuses an edit to a frozen set**: a staged change or deletion of a file in a frozen
 set's snapshot is refused, naming the set and the file (`git commit -a` and `git commit PATH` included). Propose an
 amendment instead.
- **pre-commit keeps the integration and release branches merge-only**: on a branch named as
 `[branches] integration` or `release` and also protected, a commit that is not a merge is refused. Override
 consciously with `--no-verify` or `STEWARD_ALLOW_DIRECT_COMMIT=1`.
- **R-48 waits for the first run**: a frozen confirmatory contract whose comparison output does not
 exist yet, and that has no recorded run, is NOT_APPLICABLE ("awaiting the first run") instead of INCOMPLETE, so the
 design can be pushed between the freeze and the run. After a run, R-48 is as before. R-49 `unknown` still blocks.
- **pre-commit checks an outgoing exchange item against its recipient's public term lists**. For an
 item in `exchange/outbox/` or `responses/` addressed to a peer declared under `[exchange] peers`, the peer's
 committed `steward.toml` and its lists marked `public = true` are read at its ref (read-only, as `exchange pull`
 reads it). They are applied to the path the item will have in the peer's `inbox/`. A hit refuses the commit,
 naming file:line and the peer's list:line, never the term. `exchange new` warns at once, and R-53 reports
 `R-53.recipient_term` (FAIL) for an item not yet committed. A recipient that is not declared, or whose lists
 cannot be read, or reachable only by URL (checks never fetch), gives the advisory `R-53.recipient_terms_unknown`
 ("recipient terms not checked"; R-53's status is unchanged) and a notice at commit. The item
 template now says: name projects by exchange code, give paths repository-relative.

### Fixed
- The `steward.tokens_profile/0.1` schema's description no longer depends on the Python version (3.13 dedents
 docstrings when compiling, 3.11 does not), which made the schema check fail on Python 3.13 only.
- Public CI: the installed-package check installs the `paper` and `talk` extras, which the worked example's PDF
 checks need (v1.2.0's run reported R-28 UNKNOWN there); the digest timing test allows a 0.1 s floor on fast runners.
- `steward authorize prepare spend` now validates `--budget`, `--scope` and `[spend.prices]` with the same parsers
 `spend check` uses, refusing invalid values with the expected form before writing anything for signing.
- `tokens profile`: a Codex script that opens with a bare `cd DIR` line is counted as the command on its next line,
 not as `cd` ("other").

### Fixed: known issues (sprint 6; RELEASE_v1.3.0_SPEC §1.8)
- `release audit` and R-42 no longer echo an artifact or member name that a private term matches: the finding shows
 `(member name withheld, sha256 …)` with a short hash of the name (AI4).
- A scoped check (`steward check config`) no longer walks what git ignores, such as `node_modules`, for its tree
 digest; `check --digest-only` follows the report's scope. The full check still lists every file (AI7).
- `benchmark splits`, the other `benchmark` commands and `validation show` print a `steward.error/0.1` document with
 `--format json` when they fail, as the upgrade guide says; exit codes unchanged (AI10).
- The research-records guide's brief example writes and reads the same task file, and uses `--output` (AI11).
- The bundled panel help lists Path and Review Rounds under Publication, beside Papers and Talks (AI13).
- A scoped check names areas with nothing to check `not applicable in scope`, not `not configured`; R-28's contrast
 detail reads `contrast ratio, minimum 4.5` (AI14).
- The controlled-access pattern also matches EGA experiment, analysis and submission accessions (`EGAX`, `EGAZ`,
 `EGAE`) (AI15).
- An invalid `steward.toml` is one fix in the gate line (`fix R-01 first; 85 not evaluated until it passes`), not
 "86 blocking"; a research or study ID error says IDs are lower case and offers the lower-case form (AI16).
- `steward check` walks the tree once per run, shared by every rule and the tree digest, instead of about 3.5 times
 (RA2).
- **`steward storage prune-logs [--days N] [--apply]`**: lists the run and sprint logs under `.steward` older than N
 days (default 30) and deletes them only with `--apply`; a newer log, a log git tracks, a link, a worktree and a lock
 are never deleted (RA3).
- `session close`: the "Where things stand" paragraph keeps underscores in names (`ci_local`) and cuts a long sentence
 after a whole word, marked `…` (AJ7).
- Test names are unique under `tests/` (the 0.19 review's AH1 – AH3 tests no longer share the R1 series' names);
 a test fails on a duplicate (AH-dup).

### Upgrade notes and candidate limitations
- Existing exchange items retain the verification requirement. A planning note is optional and does not change their state.
- Re-run a full check after upgrading to see the new document-quality rules. A time-limited check can return INCOMPLETE.
- The optional figure checks depend on local Poppler tools. The extension can still read reports from older supported CLI releases.

## 1.2.0 (2026-12-04): safe to leave running, every row for a person
- **Coworker blackouts** (S3 C3). `steward agents blackout AGENT --until TIME --reason TEXT` stops a worker from
 being launched until a set time; when the time is over it shows "Resume required" and stays blocked until
 `steward agents resume AGENT --id ID --reason TEXT`. The blackout holds for every project of the same user on
 the machine. Sprint and headless dispatch refuse a blacked-out worker before a worktree is made, and once more
 when the process starts; a refusal is not a worker failure. `steward agents status --availability` (new JSON,
 `steward.agents_availability/0.1`) lists blackouts and the workers running now.
- **The sprint watchdog** (S3 C2), on by default. While a sprint runs it reads available memory, swap growth and free
 disk: below 1.5 GiB available it pauses the newest task and resumes it when memory recovers; below 0.5 GiB it
 stops the running tasks and the dispatcher. Paused time does not count against a task's wall time. Swap counts as
 pressure only while it grows. `[sprint.watchdog] enabled = false` turns it off. `steward sprint resume ID` picks up
 a sprint whose dispatcher died, after checking each task's branch.
- **Lighter sprints** (S3 C1). `sprint start` checks disk and memory first and names the numbers when it refuses
 (`[sprint.resources]` floors; `--force` from a terminal). `[sprint] worktree = "sparse"` checks out only a task's
 `paths`; `"none"` runs one task at a time in the main checkout and fails a task that edits a tracked file it did
 not list. Tasks may declare `limits.mem_mb`, `[sprint.resources] mem_budget_mb` caps their sum, and tasks sharing
 a `slot` never run together. The default stays `full`, as before.
- **`steward freeze NAME --supersede`** (S3 C4) replaces the snapshot of a non-confirmatory frozen set with a new
 file list; the old record stays in the ledger. A set that was ever cited needs a decision and a signed
 `freeze.supersede` authorization. `freeze` warns when a listed file already belongs to another frozen set.
- **Public CI and publishing** (S3 D). The public repository tests every push and pull request (Linux and macOS,
 Python 3.11 and 3.13, the extension's unit tests, the built wheel installed with uv and pipx). Releases are
 published by a workflow that waits for the maintainer's approval for PyPI, the Marketplace and Open VSX.
- **Rows that name their item** (S1 C3). The typed `action` gains three optional kinds, `open_run`, `open_decision`
 and `open_milestone`. Approval notices target their request; milestone notices carry the milestone ID and title;
 open handoff decisions carry the question, its options and the source line; timeline events carry the sprint and
 task, or the milestone's title, dates and outcome; research map runs carry their state, inputs and outputs; release
 readiness gives current and expected values for versions and schemas, and the sprint or task for sprint work.
- **Needs you holds only what needs you** (S1 C2). Tasks of a closed or stopped sprint, and tasks already accepted or
 merged, leave notifications. The `next.since` history names each sprint task by its title and outcome, and a closed
 sprint is one row that opens its report.
- **Fixed, known issues** (S1 C2): split checks and R-45 report `INCOMPLETE` instead of passing when split files are
 still placeholders (AI1); `release audit` names a configured private term list it cannot read instead of returning
 a clean verdict (AI2); privacy term lists are never read through a symbolic link, and issue reports, task briefs and
 progress audits refuse to run on a missing or linked list (AI3).
- **Fixed, consumer defects** (S1 C1): `exchange respond` refuses a response as its target and points to
 `exchange state`; a sent response can be `withdrawn` with a note, and a receiver's R-53 treats a withdrawn response
 as information, not a gate failure. Creating a sprint worktree has a timeout, `[sprint] worktree_timeout_s`
 (default 300 s); on a timeout the partial worktree and its new branch are removed, the task fails with the reason,
 and the other tasks keep running. An applied amendment keeps a frozen set confirmatory. A file that cannot be read
 while hashing names its path and error number. `upgrade --check` names an install from a package index.


### Upgrade notes (from 1.1.x)
- **Update the command-line tool from PyPI** (`bio-steward`): `uv tool upgrade bio-steward`,
 `pipx upgrade bio-steward`, or `python3 -m pip install --upgrade bio-steward`. Then `steward --version` prints
 `steward 1.2.0`. In a project that runs the tool from its own environment, set `bio-steward>=1.2.0` there.
- **Update the VS Code extension from the Marketplace** (`MuizZer07.bio-steward`): Extensions, Bio-STEWARD, Update,
 or `code --install-extension MuizZer07.bio-steward --force`. Worker Availability needs `bio-steward` 1.2.0.
- **The sprint watchdog is on by default.** A sprint pauses its newest task below 1.5 GiB of available memory and
 stops below 0.5 GiB. To keep the old behaviour, set `[sprint.watchdog] enabled = false`. When the dispatcher process
 ends, the tasks it started end too; `steward sprint resume ID` picks the sprint up again.
- **Blackouts live in your user state folder** (`$XDG_STATE_HOME/bio-steward`, else `~/.local/state/bio-steward`).
 The tool refuses a folder on that path that other accounts can write, and then refuses to launch workers; the
 message names the folder and the `chmod go-w` fix.
- Every new JSON field is optional; `steward.agents_availability/0.1` is a new response. New values of existing
 fields: the sprint task states `paused` and `refused`, the authorization action `freeze.supersede`.

## 1.1.0 (2026-12-01)
- **Reply options on each message** (STW-068 C2). `exchange status --format json`, `next` and `notifications` give
 each inbox message an optional `reply_options` list: the states `exchange respond` can record for it now, a plain
 label, whether a note is required and a hint. `shipped` is offered only when this project has a release tag.
- **Facts for people, the layout left to clients** (STW-068 C1). Optional fields in `next`, `notifications`, `tidy`
 and `release readiness`: `summary` and `read_first` on the resume, `excerpt` and `decision` on messages, an
 `item_key` shared by `next` and `notifications`, and a typed `action` (one of eight kinds, with a checked target;
 no command line travels in JSON). `session close` starts the handoff with a two-sentence "Where things stand" and
 lists messages as counts plus the five newest. `exchange state` takes several IDs.
- **`steward authorize prune`** (STW-068 C1) lists the local history in the approval queue (expired and signed
 requests; `--expired` or `--signed` narrows it) and removes it after asking. It never removes a request that waits.
 `authorize pending --waiting-only` shows only what needs a person.
- **Fixed** (STW-067): `authorize pending` reports `signed` only when the tag verifies, and a new `unverified` state
 names the reason (a consumer defect); a reply's title is always `Re: <ID>`, so a peer's title can no longer make
 every reply impossible (a consumer defect); tasks of accepted or closed sprints no longer wait for review; tidy
 rows name the peer and the count; a routine response leaves notifications after 14 days; an at-risk milestone
 keeps a stable time, so "mark all read" holds.
- **Muse Code as a third worker, in beta** (STW-069). Meta's terminal coding agent (`muse`) joins Codex and Antigravity:
 `[delegation] workers` may name `muse`, `steward task dispatch --to muse` and `steward task brief --for muse` run
 or write its brief, and sprint tasks take `agent = "muse"`. Steward runs `muse exec` with Muse's sandbox and
 approval check on, read-only for a review, network `restricted` unless a task requires it, and with another
 agent's personal rules left out; a writing sprint task is committed by the sprint after Muse exits. A signed-out
 Muse is recorded and the task moves to the next worker. Its usage-limit text is not recorded yet: until then a
 Muse limit ends the task as a failure. The extension offers Muse Code (beta) in its brief and dispatch pickers.
 Beta: checked against Muse Code 1.4.25 with its offline `echo` provider only, not yet on real model runs; its
 flags, endings and sandbox behaviour may change before it leaves beta, and `task dispatch --to muse` says so.

### Upgrade notes (from 1.0.x)
- **Update the command-line tool from PyPI** (`bio-steward`), with the installer you used:
 `uv tool upgrade bio-steward`, `pipx upgrade bio-steward`, or `python3 -m pip install --upgrade bio-steward`.
 If you installed it from a git tag or a local checkout (`uv tool install "git+https://…@v1.0.x"`), switch to PyPI
 once: `uv tool install --force bio-steward` (or `pipx install --force bio-steward`). Then `steward --version` prints
 `steward 1.1.0`. In a project that runs the tool from its own environment, set `bio-steward>=1.1.0` there.
- **Update the VS Code extension from the Marketplace** (`MuizZer07.bio-steward`): in VS Code, open Extensions,
 find Bio-STEWARD and choose Update, or run `code --install-extension MuizZer07.bio-steward --force`. If you
 installed a `.vsix` pilot build, this replaces it with the Marketplace build, which then updates by itself.
 The extension works with `bio-steward` 1.0.0 or newer; with 1.1.0 it can offer reply choices and approval cleanup.
- Every new JSON field is optional; a 1.0 client keeps working. `unverified` is a new value of the approval state:
 treat it like `waiting` (it needs a person) but never sign it.
- `muse` is a new value of existing fields: `agent` in `steward.agents_status/0.1`, `steward.sprint/0.1` and
 `steward.sprint_status/0.1`, and `[delegation]` names in `steward.toml`. Nothing is removed or retyped; a client
 that checks these values against a fixed list should accept `muse`.

## 1.0.2 (2026-11-29): where to get each piece
Documentation only: no command, check or output changes. Bio-STEWARD is now on PyPI and the VS Code Marketplace, and
every piece names the others:
- **The CLI** on PyPI: `uv tool install bio-steward` ([pypi.org/project/bio-steward](https://pypi.org/project/bio-steward/)).
- **The VS Code extension** (1.0.3) on the
 [Visual Studio Marketplace](https://marketplace.visualstudio.com/items?itemName=MuizZer07.bio-steward) and
 [Open VSX](https://open-vsx.org/extension/MuizZer07/bio-steward) (listing pending): the verdict, results and cockpit
 panels in the editor.
- **The source** on [GitHub](https://github.com/MuizZer07/Bio-STEWARD) and **the citation** on
 [Zenodo](https://doi.org/10.5281/zenodo.24548977).

The README gains a "Get Bio-STEWARD" table and a "Bio-STEWARD for VS Code" section; the PyPI description, the guide's
home page and the extension's README carry the same links; the package metadata names the extension, Open VSX and
the DOI; `CITATION.cff` lists the PyPI, Marketplace and Open VSX pages. The known issues of 1.0.1 (below) still apply.

### Upgrade notes (from 1.0.1)
- Nothing to change. `uv tool upgrade bio-steward`, or `steward upgrade --to 1.0.2`.

## 1.0.1 (2026-11-29): the R1 fix pass
The fixes of the first independent review of 1.0.0 (R1: Codex and Gemini, each with a stranger test; findings
AH1 – AH32; sprint `2026-11-29-f1`, development/tasks/STW-064-r1-fix-pass-1.0.1.md). The 1.0 contract holds:
nothing is removed or renamed, every JSON change is a new optional field, and [the stability page](docs/stability.md)
now lists every exit code `steward interface` publishes with its meaning, not only 0, 1, 2, 3 and 64. One option is
new, `init --no-prompt`, and one, `task brief --strict`. `release publish --push` and `release go-public --apply`
now ask a human (below): a script that ran them unattended needs a signed authorization from 1.0.1.

### Fixed: correctness and the 1.0 contract
- **A validation for another claim no longer clears a contradiction** (AH1). A record supersedes another only for
 the same claim (the same claim-map entry, value key, or paper section); `validation new` refuses a link to another
 claim, and a committed one fails R-90 at the successor (`R-90.supersedes_claim_mismatch`) while the earlier record
 stays current.
- **A named gate carries its own R-90 evidence** (AH9): when its R-90 result differs from the default or selected
 gate's, the gate gains an optional `results` array, so each of its blockers resolves to a result in the report.
- **The exit codes are frozen and documented** (AH7, AH12), and which errors are check verdicts (a malformed
 `steward.toml`: R-01 FAIL, exit 1) and which are invocation errors (an unknown gate, no configuration). An unknown
 gate with `--format json` prints a `steward.error/0.1` document and keeps exit 64.
- **Contract snapshots** of the configuration keys and of the rule registry (IDs, default severity, gate
 membership) (AH13); emitted output of both worked examples is validated against the committed schemas, and the
 stability page says where clients tolerate added optional fields (AH11).
- **The MCP server** passes `--format json` to every tool (no deprecation notice in tool output) and accepts rule
 IDs of three digits (AH14).

### Fixed: privacy and release authority
- **`exchange export` screens with every configured term list** (AH2): a missing, unreadable or malformed list
 refuses the export, the inline `steward: allow R-07` marker has no effect, and a hit names its list and line only.
- **Controlled-access accessions** (dbGaP `phs…`, EGA) are refused on every outbound or public screen: `issue`,
 `release publish`, `release audit`, `docs build`, `exchange export` and `audit progress` (AH3).
- **The outbox screens what it files** (AH10): the rendered bytes and path are checked before writing; a refusal
 leaves neither the item nor a filed event.
- **`release publish --push` and `release go-public --apply` ask a human** (AH4): they show the tag, the scanned
 tree digest, the remote and the branch, then ask `[y/N]` in a terminal (no `--yes`). Without a terminal (CI) they
 proceed only with `--authorization steward/auth/<nonce>`, a signed human authorization for exactly that plan, used
 once; otherwise they refuse and print the `steward authorize prepare` command.
- **`trust.toml`** values are written as proper TOML strings (AH29).

### Fixed: first run
- **One configuration error, one line**: with R-01 failing, `check --summary` folds the dependent rules into
 `UNKNOWN (N): not evaluated until R-01 passes` (AH17); the full results stay in JSON and `--all`.
- **`init` never waits on a prompt** unless standard input and output are both a terminal; `--no-prompt` skips it
 (AH16). **`init --talk NAME`** appends `[talk.NAME]` to an existing `steward.toml`, as `--for paper` does (AH15).
- **`task brief --output FILE`** writes only the prompt to FILE (the launch line goes to standard error); a file with
 no task sections exits 64; `--strict` refuses a brief that still holds template placeholders (AH18).
- **Clearer text** (AH27, AH28): no pre-1.0 version tags in help; R-75's `next:` names the study and file; `1
 detail`; R-01 names the schema the file declares; a scoped run says `Checked in scope:`; a new project's first
 ELIGIBLE gate says how little it covers; `research new literature-review` is an alias of `review`.

### Documentation
- The upgrade guide's `[gates.<name>] require_validated` snippet lists the gate's rules, and a test keeps every
 snippet valid (AH8). The README says the report's `verdict` is byte-identical between runs, not the whole JSON
 (AH30), and lists the licence kit; the paper quick start describes R-10's literal check as it behaves (AH31).

### Known issues in 1.0.1
Found by the second independent review (R2) and left for a later release (Muiz, 2026-11-29). The IDs are those of the
findings register.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| AI1 | High | `benchmark splits` and `check --rule R-45` report PASS over zero samples while the split files are still `TBD` | read the `checked … across N sample(s)` count; a full `steward check` still blocks the contract through R-03 |
| AI2 | High | `release audit` leaves out a configured private term list it cannot read and still reports a clean audit | before an upload, check that every `[privacy]` list file exists and is readable (`steward check --rule R-07`) |
| AI3 | High | the term lists are read through links, and `issue`, `task brief` and `audit progress` go on when a list is missing or linked (`exchange new` and `exchange export` refuse) | keep the list files as regular files in the repository; read an item or brief before sending it |
| AI4 | Medium | `release audit` and R-42 print an artifact or member name they flagged as private | treat the audit output as private as the artifact |
| AI5 | Medium | the `[y/N]` of `release publish --push` and `release go-public --apply` can be answered by any program that has the terminal | keep agents off the release commands (the default deny list); CI already needs the signed authorization |
| AI6 | Medium | extension 1.0.0 rejects a 1.0.1 report that carries a gate's `results` | update the extension to 1.0.1 with the CLI |
| AI8 | Medium | the built-in PDF viewer lays out a placeholder for every page, so a very long document is slow to zoom | open long PDFs with another viewer (`bioSteward.pdf.viewer`) |
| AI9 | Medium | no shared end-to-end tests for unusable term lists across all commands, for the stock scaffolds, or for crossed CLI and extension versions | — |
| AI10 | Medium | `benchmark splits` and `validation show` print no `steward.error/0.1` document with `--format json` | branch on the exit code and read standard error |
| AI12 | Medium | in the packaged extension README, the links to the guide, the changelog and the notices are broken, and its banner says 1.0.0 | read them in the repository |
| AI7, AI11, AI13 – AI16 | Low | a config-only check walks ignored paths; the research-records brief example names two files; two help sections sit in the wrong group; a scoped check says "not configured" for not-applicable areas and R-28 omits "contrast ratio"; the accession pattern misses EGAE, EGAX and EGAZ; a malformed config counts 85 blocking, and research IDs must be lower case without the guide saying so | — |

### Upgrade notes (from 1.0.0)
`uv tool install --force 'bio-steward @ git+https://github.com/MuizZer07/Bio-STEWARD.git@v1.0.1'`, or
`steward upgrade --to 1.0.1`. Nothing to change in `steward.toml`. A CI job that ran `release publish --push`
unattended passes `--authorization` from 1.0.1 ([Release authorization in CI](docs/guides/publish.md)).

## 1.0.0 (2026-11-28): the stable release
Per development/design/RELEASE_v1.0.0_SPEC.md (sprint `2026-11-28-s7`, C01 – C04, then C05). From 1.0.0 to 2.0,
every command, subcommand and option that `steward interface` lists keeps its name and meaning; every
`steward.<name>/0.1` document keeps its fields and their types; the exit codes 0, 1, 2, 3 and 64 keep their meanings;
every `steward.toml` key keeps its meaning; and a rule ID is never reused nor its default severity raised. Two forms
are deprecated and removed in 2.0: the legacy `--json` option and `[validation] require_validated`. Each prints one
notice on standard error; standard output stays byte-identical. Upgrading from 0.20 or later:
[docs/upgrading-to-1.0.md](docs/upgrading-to-1.0.md). Every schema stays `/0.1`; the new fields are optional. The
check report gains one advisory rule, R-91. No command opens a network connection unless asked.

### Added
- **`steward sprint serial -- CMD…`** (C04): runs CMD under the serial lock, so one display host runs at a time.
 Inside a sprint (from `STEWARD_SPRINT_ID`, or a task branch `sprint/<id>/<task>`) it takes the sprint's own lock in
 the main checkout, where the dispatcher takes it; outside a sprint it takes a repository-wide lock,
 `.steward/serial.lock`. It exits with CMD's exit code (127 when the command is missing, 64 when none is given). A
 serial done command the dispatcher runs gets `STEWARD_SERIAL_LOCK`, so a `sprint serial` inside it runs at once.
 The prompt of a task with `requires = ["display"]` names it. See [Serial checks](docs/guides/sprint.md).
- **`steward sprint close ID`** (C04): records a stop (unless one is recorded), writes the report as `sprint report`
 does and records `closed` with the count of each task state. Refused (exit 65, nothing recorded) while a task is
 running or checking; closing a closed sprint records nothing. `sprint list` and `sprint status` gain `closed:
 {time, via}` on a closed sprint only (`via` is `close`, or `stop` for a stopped sprint whose tasks are all done or
 skipped), and `sprint watch` prints the event. See [Close a sprint](docs/guides/sprint.md#close-a-sprint).
- **`steward session history --show COMMIT`** (C04): prints the handoff file as committed at COMMIT, read from the
 Git objects; nothing in the working tree or the index is touched. COMMIT is 4 to 64 hexadecimal digits. Each
 committed handoff in `steward.handoffs/0.1` gains `show_argv`. See
 [Read session handoff history](docs/guides/single-project.md#read-session-handoff-history).
- **`steward tokens trend --claude|--codex|--gemini FILE`** (C04, repeatable), as `tokens report` has them. Logs
 named on the command line replace those of `[tokens]`; `--by sprint` stays the default. See
 [See the trend](docs/guides/tokens.md#see-the-trend-0270).
- **R-91, review rounds** (C03, advisory, the new area `review`): a round with a comment that lacks a disposition or
 a response, or a change no comment explains, is INCOMPLETE. The default gate does not require it; a named gate
 may. `steward path`'s review stage shows it.
- **`[gates.<name>] require_validated = true`** (C03): the gate includes R-90 and requires every claim in the claim
 map to have a current validation past planned. It replaces `[validation] require_validated` (deprecated, below).
- **`paper status` and the saved submission manifest** (C03): with a `manifest-submitted.json`, each paper lists the
 inputs added, changed and removed since it was saved, in the text and in the optional `since_submission` field of
 `steward.paper_status/0.1` (changes newest first by modification time, removals last).
- **The benchmark contract's `study` and `prior_work`** (C03): optional record IDs, which `steward research map`
 draws as edges in its text, JSON and SVG views.
- **The stability page and the upgrade guide** (C02, C01): [docs/stability.md](docs/stability.md), the 1.0 contract;
 [docs/upgrading-to-1.0.md](docs/upgrading-to-1.0.md), from 0.20 or later, with each deprecated form and its
 replacement. The README says what 1.0 promises.
- **The 1.0 contract test** (C01): `tests/test_contract_v1.py` compares `steward interface` and `schemas/` with a
 snapshot; a removed command, option, schema or required field, or a changed type, fails it.
- Guides with figures: closing a sprint and the locks `sprint serial` takes (the sprint guide), R-91 on a review
 round (the review guide), and which gates require validations (the validation guide and the upgrade guide); the
 CI page's 1.0 section lists every optional field added, newest task first.

### Deprecated (removed in 2.0)
- **`--json`** (C01): keeps working, standard output byte-identical, and prints one line on standard error:
 `steward: --json is deprecated and will be removed in 2.0; use --format json (steward.<name>/0.1)`, naming the
 command's own schema. `steward interface` marks each `legacy_argv` with `"deprecated": "2.0"`.
- **`[validation] require_validated`** (C03): keeps its meaning for every gate that requires R-90 and does not set
 `require_validated` itself, and prints one notice per run on standard error.
- `STEWARD_NO_DEPRECATION_NOTICE=1` silences both notices. C01's inventory of the other legacy forms is in its task
 record; the release owner decides them, and none is deprecated in 1.0.0.

### Changed
- **The package classifier** is `Development Status:: 5 - Production/Stable` (C02).
- **`release readiness`** (C04): with no CHANGELOG, item 2 is `not applicable`; it fails only when the file exists
 without the entry on top, or is a link (not read). Item 5 leaves a closed sprint out of the open ones.
- `steward sprint report` no longer fails on a done task with no branch in the ledger; it prints `?` (C04).
- `steward interface` (`steward.interface/1`) gains the optional `deprecated` beside each `legacy_argv`; the check
 report gains the R-91 result, in the order of its area.

### Upgrade notes (from 0.27.0)
- **Nothing to migrate.** Every command, option, JSON document and `steward.toml` key of 0.27.0 works in 1.0.0.
 Step by step: [docs/upgrading-to-1.0.md](docs/upgrading-to-1.0.md).
- **`--json` now writes one line to standard error.** Standard output and the exit code are unchanged. A script that
 treats any standard error as a failure, or captures both streams together, sees it: move to `--format json` (the
 document then carries a `schema` field and an error is a `steward.error/0.1` document), or set
 `STEWARD_NO_DEPRECATION_NOTICE=1`.
- **`[validation] require_validated` prints a notice when the configuration is read.** Put `require_validated =
 true` on each gate that should require validations (`[gates.<name>]`). A gate that sets it follows its own
 setting; the old key applies only to the gates that require R-90 and set nothing.
- **The check report has one more rule.** R-91 is advisory, so the default gate's verdict does not change; a
 saved report or a verdict compared byte for byte sees one more result and the area `review`. A project with no
 review rounds gets `NOT_APPLICABLE`.
- **Optional fields appear only where they apply.** `closed` only on a closed sprint (a missing `closed` means not
 closed); `since_submission` only on a paper with a `manifest-submitted.json`; `show_argv` only on a committed
 handoff (the current-file fallback has none). Read fields by name.
- **Earlier sprints read as closed.** A sprint with a recorded stop whose tasks are all done or skipped counts as
 closed (`via: "stop"`), so `sprint list` marks the finished sprints of 0.27.0 closed and `release readiness` item 5
 no longer counts them. `sprint close` also closes a sprint with failed or waiting tasks (it refuses only while a
 task runs), and those then no longer count in item 5.
- **Readiness on a project without a CHANGELOG** now says `not applicable` for item 2 where 0.27.0 failed it.
- **`sprint serial` waits for the lock without a time limit**; Ctrl-C ends it (exit 130).

## 0.27.0 (2026-11-28): the agent workspace: handoff and sprint history, token trends, release readiness
Per development/design/RELEASE_v0.27.0_SPEC.md (sprint `2026-11-28-s6`, A01 – A05 side by side, then A06).
`steward release readiness` puts the next release's checklist in one place, each item with its fix. `steward tokens
trend` groups the observed tokens by sprint, agent or day and draws them as bars. `steward sprint list` is the sprint
history, and `steward session history` reads every committed handoff with the work recorded between them. Six more
read commands gain `--format json`. Every existing `--json` and `--format json` output is byte-identical to 0.26.0,
except the two discovery documents that list commands (`steward interface`, `steward charts`), which gain entries by
addition only. The check report is unchanged (no rule is added). No command opens a network connection unless asked.

### Added
- **JSON for six more read commands** (A05, the rest of C9), each with its schema and listed in `steward interface`:
 - `steward authorize verify TAG --format json` (`steward.authorize_verify/0.1`): the result for an existing tag,
 with the action, object, signer, expiry and trust source, or the step that rejected it (exit 1);
 - `steward constitution --format json` (`steward.constitution/0.1`): the bundled version and the articles'
 headings, the last article first;
 - `steward hooks status [--format json]` (`steward.hooks_status/0.1`, a new read): each pre-commit and pre-push
 hook at Git's effective hooks path (`core.hooksPath` included) as managed, modified, unmanaged or missing, and
 whether it is executable; nothing is run;
 - `steward integrity access DATASET … --format json` (`steward.integrity_access/0.1`): the policy verdict and its
 reason (a denial exits 1);
 - `steward study fingerprint ID --format json` (`steward.study_fingerprint/0.1`): each file's state with its
 recorded and actual digests, newest first by modification time (a changed or missing file exits 65);
 - `steward talk values --format json` (`steward.talk_values/0.1`): the computed values and each value's error.

 The audit of every text-only read, and why the rest keep text (a brief, a letter or a template is the deliverable;
 a preview belongs to its write), is in the task record. See [the CI page](docs/ci.md#more-json-documents-0270).
- **`steward release readiness [VERSION] [--format text|json]`** (A04; `steward.release_readiness/0.1`): ten items
 in checklist order, each with `id`, `title`, `state` (pass, fail, unknown, not applicable), `detail` and `fix`
 (the command or file to act on): the version in every place the project writes it, the CHANGELOG's top entry, the
 default gate, the schemas, open sprint tasks, high-severity findings, a clean working tree (the process ledgers
 left out), no tag yet, the last public release and the release notices. The overall state is `ready`, `not
 ready` or `unknown` (exit 0, 1 or 3). It signs, tags and writes nothing. See
 [Release readiness](docs/guides/release.md#release-readiness-one-checklist-before-you-tag).
- **`steward tokens trend [--by sprint|agent|day] [--format text|json|svg]`** (A03; `steward.tokens_trend/0.1`):
 the totals `tokens report` computes, grouped by sprint (the default), agent or UTC day, newest first. Each group has
 its input, output, cache and reasoning tokens where the logs record them, the usage records counted, the records
 missing or incomplete, and the task count. A count a log does not record is null and named in `unavailable` with
 its reason, never shown as zero. The SVG draws one column per group, split into input and output, with light and
 dark colours, a title, a text alternative and no script. The totals equal `tokens report`. See
 [See the trend](docs/guides/tokens.md#see-the-trend-0270).
- **`steward charts`** gains the entry `tokens-trend` ("Observed tokens by sprint", `steward tokens trend --format
 svg`), first; unavailable, with the reason, when `steward.toml` names no agent log under `[tokens]` (A03).
- **`steward sprint list [--format text|json]`** (A02; `steward.sprints/0.1`): every sprint file, newest first by
 window start, with its window, dispatch mode and `max_parallel`; the task count and the count per state (as
 `sprint status` computes them); the agents and how many tasks each ran; the tasks merged, accepted by the master
 and reworked; its report; and the first and last ledger times with the elapsed seconds. See
 [Browse sprint history](docs/guides/sprint.md#browse-sprint-history).
- **`steward session history [--limit N] [--format text|json]`** (A01; `steward.handoffs/0.1`): every committed
 version of the handoff file (default `development/HANDOFF.md`), newest first, read from local git. Each has its
 commit, date and path; its state lines, tests, next steps, open decisions, open items, working agreements,
 read-first paths and signature; and `since_previous`: the commits, task records and dated decisions added since the
 handoff before it (counts and paths, no contents). With no committed handoff it shows the current file and says so.
 See [Read session handoff history](docs/guides/single-project.md#read-session-handoff-history).
- Guides with figures: release readiness, the token trend, sprint history (this repository's sprints) and handoff
 history (this repository's handoffs); the chart index figure with its sixth row; the CI page's 0.27.0 section.

### Changed
- `steward interface` lists the ten new JSON forms with their schemas, by addition only.
- `steward charts --format json` has one more entry, first; every other entry is unchanged.
- The token log readers keep a reasoning count where the log records one (Codex, Gemini; it is part of the output
 count). Claude transcripts record none. No existing document shows it, and no attribution changes.

### Upgrade notes (from 0.26.0)
- **Nothing to migrate.** No configuration or record changes are required.
- **A script that compares the whole `steward interface` or `steward charts` document byte for byte** sees the new
 entries. Read the entries by name instead.
- **Readiness runs the full check and the project's own schema script.** Item 3 takes as long as `steward check`,
 and on a gate that is not eligible (an INCOMPLETE result included) readiness says `not ready` even when `check
 --summary` shows `FAIL 0`. Item 4 runs `tools/regenerate_schemas.py --check` when the project has that file; it is
 the one program readiness runs.
- **Readiness has no "not applicable" CHANGELOG.** A project without a CHANGELOG fails item 2. A task in `checking`
 counts as running for item 5. In a worktree or clone without the staging clone (`.steward/publish`), the last
 public release is `unknown`, not a fail.
- **The token trend reads the logs `[tokens]` names**, and takes no `--claude`, `--codex`, `--gemini`, `--task` or
 `--since`. Without a log under `[tokens]` it has nothing to draw and says why. The default grouping is `--by
 sprint`; a project without sprints has one "outside sprints" group, so use `--by day`. A task whose window was
 opened by hand (`steward task start`) belongs to no sprint, even when the same ID is a sprint task.
- **The SVG's time axis runs oldest on the left**, as a time axis reads; the JSON, the text and the SVG's text
 alternative are newest first.
- **Sprint history reads `development/sprints/`**, as the other sprint commands do; there is no separate setting.
 The merged count uses the sprint report's local git check, which counts a done task whose branch tip is in the
 sprint base; a task the report cannot confirm that way counts zero, so an earlier sprint can show `merged 0`
 although its work is on the main branch. An invalid plan or ledger exits 65.
- **`--format json` refuses the write and history modes** (a usage error): `study fingerprint --write` or `--accept`, `talk
 values --write`, and `constitution --version` or `--changes`. Those keep their text forms.
- **No `ledger` read is added.** The only `ledger` command, `recover`, writes. The ledgers' chain diagnostics are
 `steward check --rule R-31 --format json`.

## 0.26.0 (2026-11-28): the research map and the chart index
Per development/design/RELEASE_v0.26.0_SPEC.md (sprint `2026-11-28-s5`, M01 and M02 side by side, then M03).
`steward research map` puts a project's questions, research records, prior work, studies, benchmarks, runs, results,
validations, papers and talks in one graph, with the references the records already hold, and draws it as an SVG.
Dead ends and contradicting validations stay in the map, marked. `steward charts` lists the SVG charts the CLI draws
for a project, each with the exact command that prints it. `steward diff runs --svg -` prints its chart to standard
output. Every existing `--json` output is byte-identical to 0.25.0, and so is the check report (no rule is added).
No command opens a network connection unless asked.

### Added
- **`steward charts [--format text|json]`** (M02; `steward.charts/0.1`): the charts the CLI draws, newest first by
 the release that first drew each one. They are the research map, the research schedule, observed tokens by task,
 runs compared (peak memory) and run duration. Each entry has its `id`, `title`, `argv` (the `steward` command, as
 a list, that prints the SVG to standard output), `available`, a `reason` when not available (for example "no runs
 yet"), and `source`, the records it is drawn from. It draws nothing itself. See
 [Find the charts a project can draw](docs/guides/charts.md).
- **`steward diff runs --svg -`** (M02) prints the run chart alone to standard output, with no table and nothing on
 standard error, so a script or the chart index can capture it. It exits 64 with `--json` or `--format json`.
- **`steward research map [--format text|json|svg]`** (M01, C18; `steward.research_map/0.1`):
 - **Nodes** have `id`, `kind`, `title`, a repository-relative `path` that exists, `state` and `marks`. They are
 ordered by kind (question, research record, prior work, study, benchmark, run, result, validation, paper,
 talk), newest first within a kind; an undated node goes by its ID, highest first.
 - **Edges** (`from`, `to`, `relation`) come only from references the records hold: a study's inputs, results and
 papers, a run's contract and outputs, a validation's claim, study, evidence and supersession, a paper's values
 and displays, a talk's paper and plan evidence, and the links of research and prior-work records.
 - **`dangling`** lists each reference to a missing local file with the file that names it, instead of drawing
 the edge.
 - **Marks:** `dead-end` (a dead-end research record), `contradicts` (a validation with a contradicting outcome),
 `superseded` (a validation a newer record supersedes) and `stale` (a fingerprinted file that changed or is
 missing).
 - **The SVG** is drawn by the CLI with no dependency, no script and no external reference, in five columns by kind,
 light and dark colours, a title and a text alternative that lists every node and edge. Dead ends are dashed and
 contradictions in the warning colour, each with a text label. A column shows up to eight nodes and says how many
 it left out.

 See [Map the research record](docs/guides/research-map.md).
- Guides with figures: the research map of the worked public-data reanalysis, and the chart index; a CI page section
 for the 0.26.0 JSON documents (M01 – M03).

### Changed
- `steward interface` lists `research map` and `charts` with their schemas. Its document gains these two entries, by
 addition only.
- `steward diff runs --svg FILE` is unchanged, byte for byte: the same table, the same file and the same line on
 standard error.

### Upgrade notes (from 0.25.0)
- **Nothing to migrate.** No configuration or record changes are required. The research map reads the record
 locations `steward.toml` already names, and it needs no `[research]` table.
- **`diff runs --svg -` no longer writes a file named `-`.** Before 0.26.0 it wrote one in the working directory;
 it now prints the chart to standard output. A script that relied on that file should name a real path.
- **The map draws only references a record holds.** A benchmark contract has no field that names its study or its
 prior work. The map links them through a prior-work record's `contract:` evidence and the contract's registered
 baseline citations, and links a study to a benchmark only when a record names it. A matching name alone draws no
 edge. A DOI, URL or accession with no local record is not a node.
- **A large map is cut, and says so.** The SVG shows up to eight nodes per column and names how many it left out; the
 text and JSON views list every node.
- **The chart index reads the records, not the charts.** `available` says the records to draw a chart exist (for
 example a run that records its peak memory); `tokens-per-task` is available once `steward.toml` names agent logs
 under `[tokens]`, and its `source` is `steward.toml`, since the logs may lie outside the repository.
- **Two run charts, one command.** `runs-compared` (peak memory) and `run-duration` are both `steward diff runs
 --svg -`, with `--metric memory` and `--metric duration`. The duration chart covers every recorded run, while the
 project site's runs page draws the last 25.
- **The research schedule's command needs `--events`:** `steward timeline --events --format svg`, as in 0.24.0.

## 0.25.0 (2026-11-28): the path to publication, review rounds and validation records
Per development/design/RELEASE_v0.25.0_SPEC.md (sprint `2026-11-28-s4`, Q01 – Q06 side by side, then Q07).
`steward path` shows a project's path to publication in eight stages, each with its state and next step. `steward
review` answers a review round one comment per file, lists what changed since the submitted manifest and builds the
response letter. `steward validation` keeps how each claim was validated, one record each, never edited, and R-90
keeps a contradicting outcome visible. `paper status` and `talk status` give each paper's and talk's readiness. The
sprint supervisor treats a refused command as "cannot run" and runs marked checks one at a time. Every existing
`--json` output is byte-identical to 0.24.0, except that the check report (`steward check --format json`,
`--output FILE`) gains one result (R-90); read the upgrade notes. No command opens a network connection unless asked.

### Added
- **`steward path [--format json]`** (Q01; `steward.path/0.1`): the stages review, submission, manuscript,
 validation, runs and results, benchmark, data and studies, and prior work, from the latest back. Each one maps to
 the check areas and records that show it, with its state (the most severe of its applicable results), its next step
 and its records, newest first. `[path] hide = [...]` in `steward.toml` leaves stages out. The review stage follows
 each round's gate; the submission stage reads the paper's `manifest-submitted.json` or a round's `submitted.json`;
 the validation stage reads the validation records and R-90. See
 [Follow a project's path to publication](docs/guides/publication-path.md).
- **Review rounds** (Q02): `steward review new | status | link | impact | letter`, kept in
 `development/reviews/<round>/` (`round.toml`, the submitted manifest as `submitted.json`, and one
 `comments/<comment>.toml` per reviewer comment).
 - `review new ROUND --manifest FILE` starts a round; `review new ROUND COMMENT` adds a comment.
 - Each comment has a disposition (accepted, partly, declined with a reason), its linked tasks and changes
 (`review link`), and a response.
 - `review status [ROUND] [--format json]` (`steward.review_round/0.1`): rounds newest first, comments in reviewer
 order, and the round's gate. A round is not eligible while a comment lacks a disposition or a response (exit 1).
 - `review impact ROUND [--format json]` (`steward.review_impact/0.1`): every paper file, figure, table and number
 that changed since the submitted manifest, each with the comments that link it. A change no comment explains is
 flagged (exit 1).
 - `review letter ROUND [--output FILE] [--draft]`: the response letter, built from the comment files, with the
 changes no comment explains listed under "Other changes since submission". It is refused while the round is not
 eligible, unless `--draft`.
 See [Answer a review round](docs/guides/review-rounds.md).
- **Validation records** (Q03; the approved brief): `development/validation/<ID>.toml` (`steward.validation/0.1`), one
 per validation of a claim: the claim and where it is made (a claim-map entry, a value key, or a paper section), the
 study, the kind, the evidence (a hashed file, an accession, a DOI, or planned), the outcome, who recorded it, and
 what it supersedes. `steward validation new` writes one record and never overwrites; `validation list | show
 [--format json]` (`steward.validations/0.1`) list records newest first, each claim's current outcomes, and the
 current contradictions. See [Record how a claim was validated](docs/guides/validation-records.md).
- **R-90 `validation.records`** (Q03, advisory): records are well formed, and the claim, study and evidence they name
 exist, with evidence files unchanged. A record is superseded by a new one, never edited or removed (the R-38
 method, over the history of HEAD). Each current contradicting outcome is listed, and R-40 names it in the claim
 map's result. A paper that still states a contradicted claim is flagged INCOMPLETE until a later record supersedes
 the contradiction or the paper names the record. NOT_APPLICABLE without validation records.
- **`[validation] require_validated = true`** (Q03): each claim of the claim map needs a current validation past
 `planned`; without one, R-90 is INCOMPLETE, so a gate that requires R-90 is not eligible.
- **`steward paper status [--format json]`** (Q05; `steward.paper_status/0.1`): each paper, newest first, with its
 spec, venue, build state and PDF, its paper rule results, and the inputs `steward paper manifest` would mark
 missing.
- **`steward talk status [--format json]`** (Q05; `steward.talk_status/0.1`): each talk, newest first, with its plan,
 its export (the PDF, or the deck of a PPTX talk without one) and its layout checks (R-28).
- **The `manuscript-review` skill answers review rounds** (Q04): one file per comment, quoted as written, one
 disposition each, the response drafted with its location in the manuscript and its evidence, every change
 `review impact` lists reported, and the letter built by `steward review letter`. It names the CLI's dispositions and
 comment form. The skill's description, and so its kit's word budget, is unchanged.
- **A refused command is "cannot run"** (Q06): Antigravity's headless "cannot prompt for" and "permission …
 auto-denied" endings are the new kind `refused`. The task moves to the next worker as for a usage limit; the agent
 stays available for other tasks. An ordinary failure is still a task failure.
- **Checks that must not run together** (Q06): a `done` command can be `{ command = "...", serial = true }`, and every
 done command of a task that requires a display is serial. A serial command waits for the sprint's lock
 (`.steward/sprints/<sprint>/serial.lock`) and holds it while it runs; the dispatcher and `sprint recheck` take the
 same lock. `sprint check` lists the serial commands and names the agents a task's `requires` rules out.
- Guides with figures: the path's stages, a review round, validation records, paper and talk status, and serial
 checks; a CI page section for the 0.25.0 JSON documents (Q01 – Q03, Q07).

### Changed
- **Partial work of a stopped Antigravity run is committed** (Q06), as Codex's has been since 0.23.0, on every
 "cannot run" ending, with a message that names the agent and says the run was stopped.
- `steward paper manifest` and `steward review` share one list of the paper's files (`manifest_paths`); the manifest's
 output is unchanged.
- `steward interface` lists `path`, `review status`, `review impact`, `validation list`, `validation show`, `paper
 status` and `talk status` with their schemas, and the record schemas of rounds, comments and validations.
- `steward.sprint/0.1` and `steward.sprint_status/0.1` change by additions only (a `done` item may be a table; a check
 may carry `serial`). `steward.toml-0.2` gains `[path]` and `[validation]`.

### Upgrade notes (from 0.24.0)
- **Nothing to migrate.** No configuration or record changes are required; `[path]` and `[validation]` are optional.
- **The check report gains one result.** R-90 is new (advisory), so the report has one more result and the area
 `validation`. Without validation records it is NOT_APPLICABLE; `steward check --summary` counts one more
 NOT_APPLICABLE. A script that compares the report byte for byte with a saved copy sees the new result. R-40's
 result changes only when a current contradicting validation names one of its claims. Every other `--json` output is
 byte-identical to 0.24.0.
- **A gate option is a setting plus a rule.** `[validation] require_validated` makes R-90 INCOMPLETE for each claim
 without a current validation. It blocks a gate only when that gate requires R-90; gates themselves have no new
 field.
- **`paper status` reports the current input set, not a saved manifest.** Its manifest line lists the inputs `paper
 manifest` would mark missing now. It does not compare with a manifest you saved earlier; `steward review impact`
 does that, against the manifest a round was started from.
- **Review rounds have a fixed folder,** `development/reviews/`, with no `steward.toml` table. `review status` and
 `review impact` exit 1 while a round is not eligible or a change is unexplained; a gate script should read the
 JSON, not only the exit status, to tell them apart.
- **The serial lock covers steward's own checks only.** It serialises the done commands the dispatcher and `sprint
 recheck` run, per sprint. It does not cover tests an agent starts by itself during its run, nor two different
 sprints at once.
- **A sprint file with `{ command, serial }` done items** needs CLI 0.25.0. Earlier CLIs, and tools that read `done`
 as a list of strings, do not read the table form; string done commands keep their task hash.

## 0.24.0 (2026-11-28): plans, the research timeline and the schedule
Per Muiz, 2026-11-28: "Good. Go on." Per development/design/RELEASE_v0.24.0_SPEC.md (sprint `2026-11-28-s3`,
P01 – P03 side by side, then P04). `steward plans` lists every plan of a project with its state, progress and drift.
`steward timeline --events` puts every dated record on one time axis and draws it as an SVG schedule. `steward next`
says what changed since the last handoff. The task board and the signing queue carry what an interface needs to show
owners, stale marks and the exact `sign` command. Every existing `--json` output is byte-identical to 0.23.0. The
`--format json` documents of `next`, `task board` and `authorize pending` gain fields, by additions only. No command
opens a network connection unless asked.

### Added
- **`steward plans [--format json]`** (P01; `steward.plans/0.1`): the project's plans, which are the roadmap rows of
 the index, the release specifications, the sprints and the milestones. Each one has its recorded state, its
 progress from the records and its drift, and names its file and line. Dated plans come newest first. Progress
 equals what `steward sprint status` and `steward timeline` report. A release specification's drift compares it
 with its snapshot at the local tag, when that tag exists. See [Plan to a deadline](docs/guides/timeline.md#list-project-plans).
- **`steward timeline --events [--format text|json|svg] [--all-projects] [--now TIME]`** (P02;
 `steward.timeline_events/0.1`): one time axis, newest first, of every record that has a date. That is milestones
 (with their buffers, their moves and their first due dates), outcomes, decisions, releases (local `v*` tags), papers
 and their reviews, research records, and sprint windows with their tasks. Each event names its source file and line.
 `--all-projects` adds the projects the exchange names, read from their own records when their checkouts are on disk;
 a peer given only as a URL is listed as not fetched.
- **The schedule** (P02): `steward timeline --events --format svg`, drawn by `charts.py`, has one lane per kind of
 record. It shows deadlines with their buffers shaded, moved dates (the old date faint), sprint windows, tasks and
 today. It has a title and a text alternative (the span, the lane counts, the coming deadlines, the newest events),
 its own light and dark colours, and no script. See the figure in
 [Plan to a deadline](docs/guides/timeline.md#the-research-timeline-and-the-schedule).
- **Since the last handoff** (P03): `steward next` and its `since` field list what changed after the session handoff:
 commits (up to 50), decisions recorded, exchange items received, sprint ledger events and release tags. They come
 newest first, each with its source. See [Where you are, what is next](docs/guides/next-and-tidy.md).
- **Owners and stale marks on the task board** (P03): `steward task board --format json` gives each task its `owner`,
 `implementer`, newest recorded `window`, and `stale` with `stale_reason`, by the same rule as `steward tidy`. The
 text form marks `(stale)`. `--now TIME` evaluates at another time.
- **The `sign` command in the pending queue** (P03): each waiting item of `steward authorize pending --format json`
 carries `sign_argv` and `sign_command`, `steward authorize sign <nonce> --expect-sha256 <sha256>`, bound to that
 payload's bytes (with `--repo` for a peer project). It is null for a signed, expired or foreign item. See the figure
 in [Sign ahead, or sign later](docs/guides/signing-ahead.md#sign-later-the-queue).
- Figures of the signing flow and of what "since the last handoff" reads, and a CI page section for the 0.24.0 JSON
 documents (P04).

### Changed
- **Schedule labels never overlap** (P04): a milestone, release or sprint name that would overlap another moves to a
 row just above the marks. If it still does not fit, it is shortened to its end (`…0.1.0-rc`) with the full name in
 its `<title>`. Close milestones, such as a release candidate and its release a few days apart, no longer write their
 names over each other.
- `steward tidy` and the task board share one stale-task rule; `steward tidy`'s output is unchanged.
- `steward next --format json`, `steward task board --format json` and `steward authorize pending --format json` gain
 fields (`since`; `owner`, `implementer`, `window`, `stale`, `stale_reason`; `sign_argv`, `sign_command`). Their
 schemas change by additions only.
- `steward interface` lists `plans` and `timeline --events` with their schemas.

### Upgrade notes (from 0.23.0)
- **Nothing to migrate.** No configuration, record or rule changes. `steward check` reports the same rules as 0.23.0.
- **Every `--json` output is byte-identical to 0.23.0**, and so are `steward timeline --format json` and its text form.
 Without `--events`, `steward timeline` behaves as before. `--format svg` and `--all-projects` need `--events`;
 without it, they exit 64.
- **Three `--format json` documents gain fields.** A script that compares `steward next`, `steward task board` or
 `steward authorize pending --format json` byte for byte with a saved copy sees the new keys. One that reads the old
 keys is unaffected. `since` is `[]` right after a handoff. `steward interface --format json` lists two more
 commands (`plans`, `timeline --events`).
- **The text form of `steward next`** gains a "Since last handoff" block between "Where you left off" and the next
 milestone, and `steward task board` marks stale tasks `(stale)`. A script that parses those lines should read the
 JSON form instead.

## 0.23.0 (2026-11-27): automatic delegation, then the biology checks
Per Muiz, 2026-11-27: "go ahead with S2"; "Steward also needs to be responsible for task delegation more frequently
… for my development claude is master". Per development/design/RELEASE_v0.23.0_SPEC.md (sprint `2026-11-28-s2`,
D01 – D03, B01 – B03, R01). A project names one master agent and its workers; a task given to `auto` goes to the
first worker that can run, moves to the next one on the same branch when a usage limit or a missing sign-in stops it,
and waits in review until the master accepts it. The biology checks gain controlled-access accessions, sample
confounding, gene identifiers and p-value sanity, analysis environments, and a contig preflight of VCF, SAM and BED
files against a declared genome. Every result code has a one-line description in `steward explain`. No command opens
a network connection unless asked. Read the upgrade notes below: `steward check` gains one rule (R-89), and existing
study records and data contracts can show new findings.

### Added
- **Delegation configuration** (D01): `[delegation]` in `steward.toml` with `master`, `workers` (in order),
 `on_limit = "next" | "master" | "wait"` and `[delegation.models]`; the agents are `claude-code`, `codex` and
 `antigravity`. A worker named twice, or a master that is also a worker, fails R-01. See
 [Delegate to other agents](docs/guides/delegation.md).
- **`steward agents setup [--yes] [--master NAME]`** (D01): finds the installed agent CLIs on PATH and in their known
 install folders (for example `~/.gemini/bin/agy`), reads each one's version and, where the agent has a local status
 command, whether it is signed in. It passes no prompt and opens no connection. It shows the `[delegation]` it would
 write as a diff and writes it after you confirm (or with `--yes`); without a terminal and without `--yes` it prints
 the diff only. It also brings the AGENTS block of `AGENTS.md` up to date (D03). `steward init` offers it in its text
 output when an agent CLI is found and there is no `[delegation]`.
- **`steward agents status [--format json]`** (D01; `steward.agents_status/0.1`): each agent as available, limited
 until a time, signed out or missing, and which one is the master. It reads the availability ledger
 `.steward/agents/availability.jsonl` (hash-chained, local) and PATH; it runs no agent.
- **"Cannot run" kept apart from a task failure** (D01): one table per agent of the endings that mean a worker cannot
 run (a usage or rate limit with its reset time when the agent prints one, not signed in, not installed, a sandbox
 that did not start). Only the end of a log and its error events are read. A limit with no printed reset time counts
 for one hour.
- **R-89 `delegation.installed`** (D01, advisory): with `[delegation]`, each agent it names is installed; INCOMPLETE
 with `R-89.missing` otherwise; NOT_APPLICABLE without `[delegation]`.
- **`agent = "auto"` and `steward task dispatch TASK --to auto`** (D02): the first available worker in `workers` takes
 the task. `steward sprint check` prints the order it will try and who can run now.
- **Re-delegation** (D02, D02b): when a worker cannot run, the supervisor records `redelegated` (the worker, the
 reason, the reset time) in the sprint ledger and the availability ledger, and starts the task again with the next
 available worker in the same worktree and branch, keeping the earlier commits. When no worker can run it follows
 `on_limit`: the master, or `waiting` until the earliest reset time (shown in `sprint status` and `steward next`).
 A limited worker is skipped until its reset time passes. With `[delegation]`, a task that names a worker moves the
 same way. A Codex run stopped by a limit has its partial work committed first, with a message that says so.
- **The master's review** (D02): with `[delegation]`, a worker's task whose `done` commands pass ends in `review`,
 with a brief at `.steward/sprints/<sprint>/<task>.review.md` (the diff summary, the commits newest first, each check
 with its output, the task records' deviations, any re-delegation). `steward sprint accept ID TASK` marks it done;
 `steward sprint rework ID TASK --note … [--to same|master]` sends it back. Tasks run by the master end in `done` as
 before. Merging stays the master's step.
- **Attempts in the agents ledger and the tokens report** (D02): each finished attempt of a delegated sprint task is
 recorded with its agent, provider, model and outcome; `steward tokens report` lists each task's `attempts` (newest
 first) with the tokens inside each one. See [Track tokens per task](docs/guides/tokens.md).
- **The skills and the AGENTS block** (D03): `using-steward` and `task-lifecycle` say when the master delegates (a
 self-contained, specified subtask with its own acceptance commands), how, and what the master keeps (review,
 merging, anything that needs a signature). The AGENTS block names the project's master and workers. The guide
 [Delegate to other agents](docs/guides/delegation.md) has a figure of the flow. Every kit's word budget still holds.
- **Controlled-access accessions** (B01): with privacy checks configured, R-07 fails on dbGaP (`phs…`) and EGA
 (`EGAD…`, `EGAS…`) accession forms in scanned text and PDF text, with the accession left out of the finding
 (`R-07.controlled_access`).
- **Sample confounding** (B01): R-75 cross-tabulates `condition` by `batch` (or the columns named by
 `condition_column` and `batch_column`) and by each of `[samples] covariates`. Complete confounding fails
 (`R-75.sample_confounding`); a condition share that differs by 80 percentage points or more across a factor's levels
 is advisory (`R-75.sample_imbalance`), shown in `--summary` and `--quiet`. See
 [Work with public data](docs/guides/public-data.md).
- **Identifiers and statistics in data contracts** (B01): a local `hgnc_table` finds previous and withdrawn HGNC
 symbols; an Ensembl column must not mix versioned and unversioned IDs (`R-83.mixed_ensembl_versions`); a
 `gene_symbol` column is checked for human or mouse casing against the linked study's organism; an exact-zero p-value
 is INCOMPLETE; adjusted p-values identical to raw ones on every row fail (`R-83.adjusted_equals_raw`); an optional
 `log_base` records the fold-change scale. See [Data contracts](docs/guides/data-contracts.md).
- **Analysis environments** (B01): `steward run` records the sha256 of a root `renv.lock` or `conda-lock.yml`; a
 study's Bioconductor tool entry must give a major.minor release.
- **Reference preflight** (B03): with `genome` and `chromosome_sizes` in a study's `[references]`, R-75 checks VCF
 `##contig` and SAM `@SQ` names and lengths, and each BED interval's contig and bounds, against the sizes file
 (gzip and BGZF included). A mismatch fails with the file, the row and both lengths (`R-75.reference_mismatch`); a
 file with nothing to compare is INCOMPLETE. Read limits: 1 MiB per line, 8 MiB per sizes file, 256 MiB per input.
- **Every result code explained** (B02): `steward explain` and `steward explain --all --format json` give every code a
 one-line description where it had no fix of its own.
- **An `analysis-review` brief template** (B02): `steward task template analysis-review` for scripts, notebooks,
 pipelines, sample sheets, tables, figures and statistics; `steward task brief` warns about more unfilled slots.
- **First-contact words** (B02): `steward init`, its `--help`, `steward.toml` and the quick start explain the
 `exploratory` and `confirmatory` profiles; the templates and guides explain a GO reference.
- A figure of sample confounding in the public-data guide, and a flowchart of the reference preflight (R01).

### Changed
- `steward check` reports R-89 (one more result; NOT_APPLICABLE without `[delegation]`).
- `steward explain`'s code list corrects `R-40.derived_binary` to `R-40.derived_binary64` and adds five codes it had
 missed (`R-53.deferred_stale`, `R-78.contamination_risk`, `R-78.id_conflict`, `R-78.prompts_not_intact`,
 `R-78.undated_cases`).
- The red-team review recommendation (`R-43.recommended`) appears for `confirmatory` projects only.
- `steward sprint status`, `steward next` and `steward tokens report --format json` gain optional fields and new
 values (`auto`, `delegation`, `attempts`, `task_review`, `task_limited`); their schemas change by additions only.

### Upgrade notes (from 0.22.0)
- **Without `[delegation]`, sprints and dispatch behave as in 0.22.0**, with one exception: a Codex sprint run stopped
 by a limit now has its partial work committed on its branch, so a `go --retry` finds it there.
- **With `[delegation]`, a worker's passing task ends in `review`, not `done`.** A script or a sprint that waits for
 `done` must run `steward sprint accept ID TASK` (or read `review` as the end of the worker's part). A task that names
 a worker moves to the next one when it cannot run.
- **The check report gains R-89.** `steward check --json` and `--format json` hold one more rule result than in 0.22.0
 (NOT_APPLICABLE until `[delegation]` exists); the other results are unchanged. A script that counts results or
 compares a saved report byte for byte sees the difference.
- **`steward explain --format json`** now gives a string `fix` for codes that had `null`; its schema is unchanged.
- **New findings in existing records.** With privacy checks configured, a dbGaP or EGA accession in a scanned file
 now FAILs R-07: keep it in a private record. A sample sheet whose condition is completely confounded with its batch
 now FAILs R-75. A study's Bioconductor version that is not major.minor now fails its record's validation. In a data
 contract, an exact-zero p-value is INCOMPLETE, adjusted p-values equal to raw ones on every row FAIL, and an Ensembl
 column that mixes versioned and unversioned IDs FAILs. The HGNC, casing and reference checks run only when their new
 declarations are added.
- An agents ledger that already used the labels `claude-code` or `antigravity` is now read by `steward tokens report`.

## 0.22.0 (2026-11-27): requests from the adopting projects, token windows, newest first
Per Muiz, 2026-11-27: "then start S1 after publishing"; "add the pulled exchange items in this"; "make sure the token
counts work"; "all tasks, milestones and everything should be latest first order". Per
development/design/RELEASE_v0.22.0_SPEC.md (sprint `2026-11-28-s1`, X01 – X06). The exchange folder tolerates the
files an operating system writes into it and names an edited received item at once; dataset access, the agents ledger
and licence checks gain what adopters' own ledgers needed; `steward tokens report` counts sprint tasks and runs with
no step by hand; and the text lists print the newest entry first. Every existing `--json` output is byte-identical to
0.21.1, and no command opens a network connection unless asked. Read the upgrade notes below: lists now print in a new
order, and two findings can newly appear in `steward check`.

### Added
- **An edited received exchange item is named at once** (X01): when one of this project's outbox items differs from
 the bytes a peer recorded in its committed receipt, R-53 is INCOMPLETE with `R-53.receipt_mismatch`, whatever the
 item's age and before any response arrives. It names both sha256 hashes, the commit the peer received, the
 `git show` command that restores the bytes, and the other way out (file the revision under a new ID). See
 [Multi-project governance](docs/guides/multi-project.md).
- **Dataset access** (X02; `development/datasets.toml`): a role `unclear`, which denies `develop` and `confirm` to a
 consumer without a role of its own; `links = [...]`, so access is denied when any linked dataset denies it (chains
 are followed, a cycle ends, an undeclared link is `R-36.unknown_link`); a consumer's table form
 `{ role, spent, excluded }`, whose `spent` and `excluded` close that consumer's own use; a top-level
 `[consumers.<id>] deny_develop_if_spent_for = ["*" | consumer, …]`; and the dataset identifiers
 `accession:<registry>:<id>` and `local:<id>`. See [Freeze, seal and approve](docs/guides/integrity.md).
- **Who may score whom, and a performance ledger** (X03): `[agents] may_score = { "<scorer>" = ["<author>", …] }`
 (R-62 FAILs a score outside it, `R-62.not_permitted`; `agents score` refuses it with exit 64); the optional attempt
 fields `--estimate-file`, `--harness`, `--harness-version`, `--parent`, `--status`;
 `steward agents event TASK --kind assigned|implemented|reviewed|merged|verified --time T`; and
 `steward agents list [TASK] [--format json]` (`steward.agents_list/0.1`), newest first. See
 [Multi-project governance](docs/guides/multi-project.md#the-agents-ledger).
- **Licence use kinds** (X04): `[licence] use = { "<package>" = "linked" | "bundled" | "invoked" }`, default `linked`.
 A copyleft package that is only `invoked` as a separate tool passes R-80 with its obligations stated; `bundled` is
 judged as `linked`; the deny list wins for every use. A `use` name that matches no package is a note,
 `R-80.use_unmatched`. `licence inventory --json` gives `use` for each declared package. See
 [Govern licences from the first commit](docs/guides/licence.md).
- **Token windows from the records** (X05): `steward tokens report` also counts each sprint task's window from its
 sprint ledger (running to done, failed or skipped; labelled `sprint <id> <task>`) and each `steward run` from its run
 record (`run <run-id>`), beside the windows made by hand. `--format json` names each window's `source` and `ledger`
 in a new `windows` list per task. See [Track tokens per task](docs/guides/tokens.md).
- Every document schema in `schemas/` has a `description` that says in which order its lists are written.

### Changed
- **Files the operating system writes are not exchange entries** (X01): R-53 leaves out an untracked entry in
 `exchange/` or its subfolders that git ignores (one `git check-ignore` with the safe git settings) or that has an OS
 metadata name (`.DS_Store`, `Thumbs.db`, `desktop.ini`, `._*`). A tracked unknown file, or one that is neither
 ignored nor an OS metadata name, still FAILs. An untracked `._ID.md` is no longer read as an item.
- **Newest first in the text views** (X05): `task board` (by each file's latest commit), `timeline` (latest due first),
 `decisions`, `exchange status`, `sprint status`, `authorize pending`, `authorize sign-pending`, `authorize list`,
 `issues inbox`,
 `diff runs`, `study list`, `next` and `tokens report` print the newest entry first (by date, then ID, highest first).
 The versioned JSON keeps its order.
- **`steward sprint start` with no task ordered waits for an order** (X05) until the window ends or
 `steward sprint stop`, instead of exiting. Once it has started a task it returns as before.
- **R-71 in a task's worktree** (X05) reads the sprint ledger of the main checkout, so it passes after `sprint add`
 there as it does on main.

### Upgrade notes (from 0.21.1)
- Existing `--json` outputs are unchanged, including `tokens report --json` and `tokens check`, which keep the windows
 made by hand and the agents ledger only. To read the sprint and run windows, use `--format json`.
- **Text order.** A script that reads the text of one of the lists above and expects the oldest entry first must
 reverse it, or read `--format json`, whose order is unchanged and stated in its schema.
- `steward check` can newly report `R-53.receipt_mismatch` (INCOMPLETE) for an outbox item edited after its peer
 received it: restore the received bytes or re-file the revision under a new ID. With outbox items present, R-53 now
 reads the declared peers (and the machine's project registry unless `STEWARD_NO_REGISTRY=1`) on every check; URL
 peers are still not fetched.
- R-36 can newly FAIL with `R-36.unknown_link`, and R-62 with `R-62.not_permitted`, only in files that use the new
 settings. Earlier `datasets.toml`, `[agents]` and `[licence]` declarations give the same answers as before. A
 consumer's plain `"spent"` keeps its meaning (that consumer may still develop); use `{ spent = true }` to close its
 own use.
- A script that ran `steward sprint start` with no task ordered, expecting it to return, now waits: give an order
 first, or run `steward sprint stop`.

## 0.21.1 (2026-11-27): the logo
Per Muiz, 2026-11-27: "lets make a logo and use it everywhere"; "make the tick green … DNA helix a litte fade in the
background.. make the Font colors single"; "cut 0.21.1". Branding and documentation only; no change to checks,
formats or behaviour.

### Added
- **The Bio-STEWARD logo**: a shield with a rounded green check mark over a faint DNA double helix, on a
 teal-to-indigo gradient, with the name in Poppins SemiBold (SIL Open Font License 1.1, as outlines). Files and
 colours: `docs/assets/LOGO.md`. It heads the README and the PyPI description, and it is the documentation site's logo
 and favicon. The VS Code extension uses the same mark as its icon, and a one-colour version in the activity bar.

### Changed
- README badges use colours that keep white text at a contrast of 5:1 or more, and the README states the current test
 count and the Linux test runs.
- The documentation site's colours follow the logo in light and dark mode.

### Upgrade notes (from 0.21.0)
- None.

## 0.21.0 (2026-11-27): the cockpit
Per Muiz, 2026-11-27: "go for the cockpit cli release. we want this to be MVP before going to marketplace". Per
development/design/RELEASE_v0.21.0_SPEC.md (sprint `2026-11-27-cli-0.21`, W01 – W12). The CLI
now answers, as versioned JSON for the terminal, CI and agents, the questions a session starts with: where you left
off, what waits, what is stale, what was decided, which CLI is newest, and what every command emits. Every new JSON
output has a schema in `schemas/` (bundled in the wheel) and a `schema` tag; every existing `--json` output is
byte-identical to 0.20.7. No command opens a network connection unless asked (`upgrade --check --online`). The
biology checks planned for 0.21 move to 0.22.0. Read the upgrade notes below: a missing `steward.toml` now exits 78.

### Added
- **`steward interface --format json`** (STW-047 C1; `steward.interface/1`): from any directory, the commands that
 emit JSON with the arguments that ask for it, their schema IDs, the bundled schema files, Steward's exit codes and
 the error schema. The schemas ship in the wheel (`steward.resources.schemas_dir`). See [CI](docs/ci.md).
- **`--format json` with a `schema` tag on every read command that had `--json`** (STW-047 C2): `audit progress`,
 `benchmark results`, `benchmark splits`, `diff impact`, `diff run`, `diff runs`, `exchange status`,
 `licence inventory`, `pins status`, `research list`, `storage audit|scan|verify`, `study list`, `timeline` and
 `tokens report`. `--json` is unchanged. The tagged `exchange status` document holds its rows in `items`.
- **`--format json` for the status and record views** (STW-050 C9): `task board`, `authorize pending` (the full nonce,
 the payload's SHA-256, action, scope, budget, expiry and peer), `authorize list`, `authorize keys`,
 `sprint status`, `session start`, `study show`, `integrity status`, `spend status`, `release status`,
 `channel status`, `paper values|displays|citations`, `talk plan` and `talk prefs`, each with its schema.
- **A `[tokens]` table** (STW-050): the local log files of each agent (`claude`, `codex`, `gemini`) for
 `steward tokens report`, relative to the project. See [Track tokens per task](docs/guides/tokens.md).
- **`steward decisions [--format json]`** (STW-048 C14; `steward.decisions/0.1`): the dated decisions of the logs
 with their quotes, decision and consequences, and the open questions with their options from the project index and
 the session handoff, each with its file and line. See [Read decisions and open questions](docs/guides/decisions.md).
- **Drift in `steward timeline --format json`** (STW-048 C15): date, scope and order drift of the milestones against
 their git history, each change with its matching decision or none. See [Plan to a deadline](docs/guides/timeline.md).
- **`steward upgrade`** (C20, STW-058; `steward.upgrade/0.1`): `--check` reports the installed version, the newest
 known one (from received release notices; from PyPI only with `--online`), the install method (uv tool, pipx, pip,
 or a declared channel) and the exact install command. `--to VERSION` runs that command in the foreground after you
 confirm in an interactive terminal; an older version needs `--allow-downgrade`. See
 [Upgrade the CLI](docs/guides/upgrade.md).
- **Waivers in gates** (STW-055): a signed waiver of an R-43 finding is listed in the gate's `waived` entries (rule,
 finding, the status it covers, the authorization tag) and named by `--summary`, and is counted neither as passed nor
 as blocking. See [Release software and containers](docs/guides/release.md).
- **Self-reporting** (STW-054): `steward issue "…"` and `steward issue --from-last-error` file a toolkit defect in the
 exchange outbox, screened against the project's term lists and local user paths, with no network call. A toolkit
 fault prints a hint and keeps one local diagnostic, `.steward/last-error.json` (error type, toolkit frames,
 fingerprint, version, command, flag names, exit code); nothing is filed unless you run `steward issue`.
 `steward issues inbox [--format json]` (`steward.issues_inbox/0.1`) groups received reports by fingerprint. See
 [Report a toolkit defect](docs/guides/report-a-defect.md).
- **`steward task dispatch TASK --to codex|antigravity [--implement] [--inline] [--model …]`** (STW-046): runs a task's
 brief with another agent, headless, the way each needs: Codex with `--skip-git-repo-check` and a read-only (or, with
 `--implement`, writable) sandbox; Antigravity with `--sandbox` and a session-only allow-list of read-only commands,
 never `--dangerously-skip-permissions`. A review runs in a clean, detached checkout of the current commit, removed
 afterwards; a file the reviewer changed is reported; an empty report is refused. `--inline` puts the documents the
 task names (its `git diff` ranges and files) in the prompt and asks for an answer in text only, for an agent whose
 tools are refused. See [dispatching](docs/guides/dispatch.md).
- **Machine-readable explain, digest, init plan and skills** (STW-047 C3, C5, C7, C8; schemas in `schemas/`):
 `steward explain R-xx --format json` and `steward explain --all` (`steward.explain/0.1`);
 `steward check --digest-only --against REPORT --format json` (`steward.digest/0.1`), which recomputes a saved
 report's inputs digest without evaluating a rule and says whether the report is current;
 `steward init --dry-run --format json` (`steward.init_plan/0.1`); `steward skills list [--format json]`
 (`steward.skills/0.1`), which shares R-60's code for the state of each copy. See [CI](docs/ci.md).
- **Each result names its `area`, and a report names its `scope`** (`verdict.scope`: a full run, the areas, or the
 rule of `check --rule`). A report also lists its inputs (`verdict.inputs`) and a digest of the repository's file
 list (`verdict.tree_digest`), for `--digest-only`. All four fields are optional in `steward.report/0.1`, so earlier
 reports still validate.
- **A location contract for result details** (C4): `path`, `line`, `column`, `end_line`, documented in
 [CI](docs/ci.md). R-07 and R-09 details gained `column`; R-57's `duplicate_id`, `unknown_status` and
 `not_on_board` gained `line`.
- **`steward next`** (STW-048 C10; `steward.next/0.1`): where you left off (the handoff's next steps and open
 decisions), the nearest milestone with its blockers, what waits on you (signatures, decisions, exchange items with
 no decision, sprint tasks waiting for an order, failed, or done and not merged), what waits on agents, and the tidy
 counts; each item with its source record and one command. `--brief` is a short text for an agent starting a
 session; `--now TIME` evaluates at another time, as does `steward timeline --now`.
- **`steward tidy`** (STW-048 C12; `steward.tidy/0.1`): stale open tasks, board statuses a sprint ledger
 contradicts, own exchange items open after their response, a stale handoff or index, exchange items not delivered
 or not received, merged sprint branches and their worktrees, and memory entries in the folders of `[tidy] memory`.
 Read-only; `steward tidy --archive ID…` moves the named task files to `[tidy] archive`, only when run. Thresholds
 in the new `[tidy]` table. **R-88** (`tidy.stale`, advisory, area `tidy`) reports the counts in `steward check`
 when `[tidy]` is declared. The `task-lifecycle` and `progress-audit` skills tell agents to name the stale items for
 each project and ask before archiving or deleting.
- **`steward notifications`** (C21; `steward.notifications/0.1`): one feed of a newer CLI named by a release notice,
 new exchange items, sprint tasks finished, failed or waiting for an order, approvals waiting, a gate turned not
 eligible since an earlier report (`--against REPORT`), and milestones at risk or late; each with an ID, a time, a
 kind, a source and its next command. No network call. See
 [Where you are, what is next, what is stale](docs/guides/next-and-tidy.md).
- **`steward authorize sign NONCE --expect-sha256 HASH`** (STW-050, STW-057): signs only if the payload's bytes still
 have the SHA-256 you were shown (the `payload_sha256` of `authorize pending --format json`); otherwise it refuses
 and signs nothing. See [Sign ahead, or sign later](docs/guides/signing-ahead.md).
- **Sprint adapters with task permissions** (STW-051): a task's `permissions` (`read-only`, `edit`,
 `edit-and-run`; default `edit`), `allow` and `deny` lists are mapped to each agent's own flags. Claude Code gets
 `--permission-mode`, `--allowedTools` and `--disallowedTools`; Codex gets its sandbox (`-s read-only` or
 `-s workspace-write`), and the sprint commits its work after it exits, since its sandbox cannot write `.git` (S4);
 the new `antigravity` adapter gets `--sandbox` and a session-only settings file with allow and deny lists. A
 default deny list (push, merge, rebase, reset, tag, `steward authorize|release|spend|unseal|sprint`, publishing)
 applies to every agent task, and a task's `allow` cannot name an entry on it. `requires = ["display", "network"]`
 declares what a run needs; a sprint file that asks an adapter for something it cannot offer (Codex has no display)
 is not valid. `steward sprint check` prints the permissions of each task and warns about a read-only agent task.
 The ledger's `running` record names the agent, model and permissions (S5). See [the sprint guide](docs/guides/sprint.md).
- **Task logs and a live status** (STW-052): each task's output goes to `.steward/sprints/<id>/<task>.log`
 (git-ignored), and the agent adapters ask for their JSON event stream. `steward sprint status --format json`
 (`steward.sprint_status/0.1`) adds the window's state and, per task, its agent, permissions, start and end times,
 run ID, run log and task log (S7), the commits and changed files on its branch, the last commit's subject, the last
 tool step (tool and command on one line, never file contents) and the uncommitted paths. `steward sprint watch ID`
 prints one line per new event (states, orders, commits, tool steps) and ends when nothing runs and nothing ordered
 waits. No model is called.
- **`steward sprint recheck ID TASK`** (S2): runs a failed task's done commands on its branch's current head and
 records `done` (with its checks and commit) or `failed`, by the human.
- **`steward sprint add ID TASK`** (S6): a task written into the sprint file after the sprint opened is `proposed`
 until it is added; the `added` record keeps R-71 satisfied.
- **`steward check --fail-on fail|incomplete`** (S10): for scripts, a non-zero exit when any result is FAIL (or not
 passing), also outside every gate.
- **`[sprint] base` and `[sprint] worktree_root`** (S8, S9): the branch the work starts from, and where worktrees go
 (shorter paths for tools with path limits). Done commands and task commands get `STEWARD_SPRINT_ID`,
 `STEWARD_SPRINT_TASK`, `STEWARD_SPRINT_BRANCH` and `STEWARD_SPRINT_BASE`.
- **`steward run --run-id ID`**: the sprint dispatcher passes it to link a task to its run.

### Changed
- **The sprint dispatcher reads the sprint file before each dispatch** (S1): a change is printed and recorded (a
 `reloaded` record); an invalid file is not used. Each `running` record carries the task definition's hash.
- **`steward sprint start --watch` stays** after a failure while the window is open and a task can still become ready
 (a retry, a recheck or an order); it ends when every task is finished, at `sprint stop` or when the window ends (S3).
- **"Uncommitted changes in its worktree" names the paths** from `git status --porcelain` (S14).
- **`steward sprint status`** names a window that is not open (S11) and the log of a running task.
- **`steward sprint report`** reads the merge state from git (S13): a merged branch is no longer listed as waiting,
 and the report's table has a `Merged` column naming the merged commit.
- **`sign-pending` shows what you sign** (STW-057): each payload's control and invisible characters (terminal
 escapes, carriage returns, bidirectional and zero-width characters, bytes that are not UTF-8) are printed as
 escapes such as `\x1b`, `\r`, `\u202e`, with a warning that counts them, and a backslash is printed as `\\`. The
 payload's SHA-256 and its action are printed before each prompt and named in it. The payload is checked again
 from the bytes just read: one that changed since it was listed is skipped. `authorize pending` prints a summary's
 control characters the same way.
- **No `steward.toml` exits 78, not 64** (STW-047 C6). A command that needs a project prints the same message on
 stderr and, with `--format json`, a `steward.error/0.1` document on stdout. `steward interface` lists exit 78 and
 the error schema.
- **A linked exchange folder at `steward exchange init`** is refused with exit 65, as in the other exchange commands,
 instead of an internal error.

### Fixed (independent review)
Findings of the independent review of 0.21.0 (STW-059), fixed before the tag:
- F1: `authorize sign` refuses a payload whose `repo_id` is not this repository's, and `authorize pending` lists it as `foreign`, never as waiting.
- F2: the signing tag is made with `--cleanup=verbatim`, so a repository's `core.commentChar` cannot change the signed bytes.
- F3: an oversized or non-UTF-8 pending payload is refused, Ctrl-D at the `sign-pending` prompt answers no, and a multi-line summary stays on its row.
- F4: `upgrade --to` and `channel use --yes` run the installer from an empty temporary folder, with `python -P` and `uv --no-config`.
- F5: `upgrade --check` counts only release notices that were received and still match their receipt; the exit-78 wording of the upgrade guide is corrected.
- F6: a fault in `authorize` or `stranger-test` records its subcommand in `.steward/last-error.json`.
- F7: a running sprint task keeps the definition it started with; an edit of the sprint file made while a task runs is recorded and used only after `steward sprint reload`, and never for the running task.
- F8: sprint `allow` entries are compared in a normal form (spaces, program paths, wrappers such as `env` and `sh -c`, `git -C`), an entry that covers a denied command or runs any command is refused, Antigravity's edit-and-run list has no `env`, `python` or `uv`, and a review dispatch has its own read-only list.
- F9: the Codex commit step runs git without hooks or repository-selected programs, task worktrees and logs are never made through a linked folder, and `sprint check` says that Codex's deny list is not enforced and what its network setting allows.
- Dispatch: a read-only review runs in a local clone with its own `.git`, so `git log`, `git diff` and the tests work inside the reviewer's sandbox while the source repository is not written.
- F10: `pins status --format json` no longer fails on a retire-eligible pin (its `object` is a string in the schema).
- F11: `steward interface` names `shards plan`, and the schemas it lists for `paper manifest` and `shards plan` are now in `schemas/`.
- F12: `timeline --now` and `next --now` use that time when they read pending signatures for a milestone.
- F13: a malformed `notifications --against` report exits 65 with a `steward.error/0.1` document, upgrade notices in `notifications` use the `upgrade --check` version test, and `tidy --archive` refuses a repeated ID or colliding file names before it moves anything.

Findings of the second review, of the fix pass (STW-060), fixed before the tag:
- N1: a sprint `allow` entry may no longer start with a shell, a wrapper, a launcher (`env`, `sudo`, `bash`, `uvx`, `npx`, …) or an interpreter of any version (only `python -m pytest` / `python3 -m pytest`), program names are compared in lower case, and git, gh, npm, uv, cargo, twine and steward need their subcommand named with no option before it; Antigravity's edit-and-run list and an implementation dispatch's list follow the same rule.
- N2: `authorize sign` refuses, and `authorize pending` lists every payload as `foreign`, when the repo_id pinned for this checkout differs from the one in `steward.toml`.
- N3a: a reload order while the sprint file cannot be read is recorded as not valid, and an order clears an edit that was held and then reverted.
- N3b: `task dispatch` exits 64, not 70, when the dispatch folder is a link.

Found by the Linux test run before the tag:
- `exchange init` and a one-way `exchange new` released the directory descriptor they held for a rollback only when the process ended (four per `exchange init`, one per one-way item), so a long-lived process such as the MCP server could run out of descriptors.
- An exchange rollback recognised the file it created by its device and inode alone. Linux reuses a freed inode number at once, so a different file swapped in under the item's name could be taken for it and removed; the identity now includes the file's size and modification time.

### Upgrade notes (from 0.20.7)
- **Exit 78.** A script that tests for exit 64 to detect "not a steward repository" (no `steward.toml`) must test for
 78. Exit 64 remains a usage error or an invalid `steward.toml`. With the legacy `--json` flag, stdout stays empty on
 exit 78; with `--format json` it holds a `steward.error/0.1` document.
- Existing `--json` outputs are unchanged. To read the new fields, switch to `--format json` and check its `schema`
 tag; `steward interface --format json` lists each command's schema.
- A gate that requires R-43 no longer blocks on a finding covered by a signed waiver; the waiver is listed under the
 gate's `waived` entries.
- A toolkit fault now writes `.steward/last-error.json` (no argument values or file contents). Keep `.steward/`
 git-ignored; nothing leaves the project unless you run `steward issue --from-last-error` and commit the item.
- `steward check` now lists every file of the repository by name (not contents, `.git` excluded) for the report's
 file-list digest.
- A report has one more result, R-88 (NOT_APPLICABLE until `[tidy]` is declared), and one more area, `tidy`.
- Sprint agent tasks now run with permissions (`edit` by default) instead of the agent's headless defaults, and the
 default deny list always applies. Set `permissions = "edit-and-run"` for a task whose agent must run commands.
- A task added to a sprint file after the sprint opened is not dispatched until `steward sprint add`. An ended
 sprint's saved report gains the `Merged` column, so R-72 reports it stale until `steward sprint report` runs again.
- An edit of a sprint file made while a task runs takes effect only after `steward sprint reload ID`. A sprint `allow`
 entry such as `git`, `env`, `python` or `/usr/bin/git push` now makes the file invalid; name the exact prefix.

## 0.20.7 (2026-11-26): Bio-STEWARD for VS Code
Per Muiz, 2026-11-26: "go with the next release from main". This release carries the official VS Code extension in
`editors/vscode/`, versioned separately (pilot build 0.0.4; 0.1.0 is its first public release). The extension
shows what the `steward` CLI found: the gate and its results, the Problems panel, rule explanations, freshness, the
next milestone, the last handoff, Agent Skills and a running sprint. It calls no AI model, uses no network and runs
nothing in an untrusted workspace. One security fix to signing (below); no change to the CLI's checks or formats.

### Added
- `editors/vscode/`: the extension's source, tests, figures and README. Publisher `MuizZer07`, extension ID
 `muizzer07.bio-steward`. It is tested with this CLI and needs 0.20.6 or newer.
- `docs/guides/vscode.md`: the guide (in the documentation site's navigation), and a VS Code row in "Works with".

### Security
- **The program that signs authorizations is pinned.** `steward authorize sign` and `sign-pending` now run `git tag -s`
 with `gpg.format=ssh`, `gpg.ssh.program` set to the same pinned `ssh-keygen` that verifies, and no
 `gpg.ssh.defaultKeyCommand`. Before, a repository's own `.git/config` could name the signing program, which would
 run as the human with their key agent. Found by the independent review of the VS Code extension's approval
 cards. The key may still come from any git configuration: a signature by a key that is not an allowed signer is
 refused when verified, as before.

### Changed
- `[publish] binary` names the extension's figures and its compressed test fixture, so the public export accepts
 them.

### Upgrade notes (from 0.20.6)
- None. The extension is optional; install it from the VS Code Marketplace once it is published, or from its `.vsix`.

## 0.20.6 (2026-11-26): the full name, and the DOI
Per Muiz, 2026-11-26: "you didnt mention what STEWARD stand for in any of the places.. this is important … add doi to
the public repo and everywhere"; "in the readme add if someone uses this toolkit, they should cite it". Metadata and
documentation only; no change to checks, formats or behaviour.

### Changed
- The full name, **Bio-STEWARD: Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and
 Development**, with its subtitle, *The engineering and integrity layer for agentic computational biology*, in
 `CITATION.cff` (the Zenodo title), the README, the documentation home, the PyPI description, the Claude Code plugin
 and the JOSS draft.
- The concept DOI, [10.5281/zenodo.24548977](https://doi.org/10.5281/zenodo.24548977) (every version): a README badge,
 a **Cite** section with a BibTeX entry and a request to cite the toolkit when it is used, `doi:` and keywords in
 `CITATION.cff` (GitHub's "Cite this repository"), the documentation home and the PyPI page.

### Upgrade notes (from 0.20.5)
- None.

## 0.20.5 (2026-11-25): the author, for citation
Per Muiz, 2026-11-25: "here is my orcid id … add this in the citation". Metadata only; no change to checks, formats or
behaviour.

### Changed
- `CITATION.cff`, `pyproject.toml` and the JOSS draft name the author: Muiz Khan (ORCID 0000-0003-2039-7079), Wayne State
 University. Zenodo reads `CITATION.cff` for the DOI record.

### Upgrade notes (from 0.20.4)
- None.

## 0.20.4 (2026-11-25): the public README and documentation, checked
Pre-release, not on PyPI. Per Muiz, 2026-11-25: "make sure everything in the read me and docs are accurate.. also have
a list of agents/capabilites it is offering". Documentation only; no change to checks, formats or behaviour.

### Added
- [What it offers](docs/capabilities.md): the agents it works with, its 24 Agent Skills by kit, its commands by what
 you do and its 81 rules by area, generated from the toolkit (`tools/build_capabilities.py`; a test keeps it current).
- `tools/check_docs.py` and a test: every link in the public README and docs reaches a published file, every documented
 command and option exists, every rule ID named exists.

### Fixed
- README: a plain version badge (the status badge's escaping was fragile), current test count, the newer commands in
 the command table (`data fetch`, `example`, `check --rule`, `compare`, `tokens`, `licence`, `release go-public`,
 `stranger-test`); the roadmap removed; no link into the private development records.
- The paper guide named `paper displays --lock`; the option is `--record`.
- The CI guide installs from the public repository first; the token steps are for a private fork.

### Upgrade notes (from 0.20.3)
- None.

## 0.20.3 (2026-11-25): public on GitHub; going public with a release mirror, for any project
Pre-release, not on PyPI. Per Muiz, 2026-11-25: "make this Bio-STEWARD-dev and Bio-STEWARD for the public one.. add
this in the release option 1 feature in the package as well". The first public release: development continues in a
private repository; each release is published to the public one (model A). Tasks STW-043 and STW-044. 0.20.2 was not
tagged: its changes, and the fixes from its review, ship here.

### Added
- **`steward release go-public --owner OWNER --name NAME [--dev-name …] [--tag …] [--apply]`** (STW-044): the
 readiness of a release for the public (its export scanned as `release publish` does, each kind of finding with its
 fix), the plan (rename the development repository, point `origin` at it, create the public repository, record
 `[publish]`, publish the tag), and with `--apply` the steps in order, refused while anything would leak. The release
 repository is created private, so the owner looks before it is made public (`--public` to skip the look). See
 [publishing](docs/guides/publish.md#go-public-in-one-command).

### Fixed (the 0.20.2 review, STW-042, Gemini 4 Neon; development/assessment/2026-11-25-review-v0.20.2-192ebfa.md)
- **`study fingerprint --accept`** (AQ1): edits only the named file's own entry (inline or table form, either quote
 style; never a samples matrix or a comment), replaces its sha256 and size from one read and drops the archive's md5,
 then parses the record again: the file carries the new digest and every other file its old one, or nothing is
 written. `--accept ""` and `--accept` with `--write` refuse.
- **R-87** (AQ2): records are read without following links and must hold a report's title; a future-dated record is
 ignored and said so; the record is the verdict's evidence; a hyphen in a tag (`v1.0.0-rc1`) is read correctly.
- R-83 with only `p = 0` no longer says a file is missing (AQ3).
- `stranger-test brief` (AQ4): runs from a folder beside the repository and reads the brief by its full path
 (`--output` honoured); a tag or a repository path that is not a plain value is refused.
- Zenodo (AQ5): two files of one name in different folders keep their folders in the local name; `--file` takes the
 archive's key or the local name.
- The benchmark guide's fix step (AQ6); `task template --output` makes folders anywhere and never overwrites (AQ7);
 R-75's general hint and `check --rule` order details most specific first (AQ8); `task brief --output` changes only
 its footer, with the path as given (AQ9).

### Fixed (the re-verification, STW-045, Gemini 4 Neon; development/assessment/2026-11-25-reverification-v0.20.3-604c692.md)
- AQ1 – AQ6 verified. AR1: the public export names no adopter: this project's own `steward.toml` (its exchange table)
 and a one-off internal tool stay private, an example in the scrub tool is synthetic, test names are neutral, and a
 test scans the whole export against the project's own codes and adopter names (read at run time).
- AR2 – AR4: `go-public` records `[publish] remote` first (also into an existing table); before any change it refuses
 a `[publish] remote` naming another repository, a tag that is not a semantic version, a missing or signed-out `gh`,
 and a public repository it cannot rule out; an SSH `origin` stays SSH; the plan is shell-quoted; a missing author is
 not ready.

### Changed (a public-ready export, STW-043)
- Adopters' item IDs in source, tests and docs are neutral references (`FB-018`); test data and names use neutral
 codes; synthetic home paths in tests are built at run time. The development history keeps the originals.
- Bio-STEWARD declares `[publish]` (the public repository, the public author, the binaries checked by hand),
 `[licence] distribution = "public"` with development tools set apart, and ships `THIRD_PARTY_NOTICES.md`.

### Upgrade notes (from 0.20.1)
- No configuration changes. To go public the same way: `steward release go-public --owner … --name …`.

## 0.20.2 (2026-11-25, not tagged; shipped in 0.20.3): the stranger test for any project; what the Codex stranger test met
Pre-release, not on PyPI. Per Muiz, 2026-11-25: "yes do it. also add this stranger test in the features … keep this
generic". From the STW-016 stranger test by Codex (development/assessment/2026-11-25-stranger-test-v0.20.1-codex.md).
Tasks STW-040 and STW-041.

### Added
- **The stranger test, for any project** (STW-041; `[stranger_test]`, `steward stranger-test brief|record`, R-87
 advisory): before a release, an agent that has never seen the project installs the release in an empty folder,
 reads only what a newcomer sees, tries the project's own declared missions (between first contact and "follow one
 guide, then break something and fix it"), and reports a verdict, a friction log, unclear words, the output it had to
 read, and ranked suggestions for the project's audience. The report is filed in `development/assessment/`; R-87
 reports when none is recent. Nothing in it is specific to a field. See the [stranger-test
 guide](docs/guides/stranger-test.md).
- `steward study fingerprint ID --accept PATH`: record a changed file's new bytes on purpose (its sha256 and size; the
 archive's md5 dropped).
- `steward task template NAME --output FILE` (folders made).
- R-83: p-values of exactly 0 (an underflow) are reported once per column; an adjusted column equal to the raw one on
 every row fails.

### Changed
- A changed input's next step names both ways out: restore the file, or accept the new bytes on purpose.
- Each result's most specific details come first (a sample finding before the changed digest of its file).
- A new project's summary names its passing rules and says that an eligible gate there means nothing is broken, not
 that anything is verified; the release-review recommendation appears only in confirmatory projects.
- R-45's checked detail and R-76's draft detail are in words (R-76 names the fields to fill for each kind).
- `task brief` warns about template placeholders left in a task, says "none yet" for an empty history, and its footer
 names the file it was written to; Codex's read-only note and the acceptance criteria agree.
- `data fetch`: a missing archive record or an unreachable archive is a clear refusal; a Zenodo file in a folder is
 saved under its own name. Checked live once against ENA (resolution and md5s), ArrayExpress and Zenodo (downloads).

### Fixed
- The research-review install hint (it named `--for reanalysis`, which does not install a skill into an existing folder).
- Docs: the README no longer says the toolkit never fetches data; "CEL" explained; a runnable three-sample split check
 in the benchmark guide; installing without network; a glossary (profile, gate, GO reference, advisory, stranger test).

### Not in this release
- Built-in controlled-access identifier patterns for R-07: dbGaP and EGA study and dataset accessions are public
 metadata that papers must cite, so a pattern would flag correct text; participant-level identifiers have no common
 shape. Use a project term list for the identifiers that must stay private.

### Known issues in 0.20.2
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| — | — | 0.20.2 has had no independent re-verification yet | treat R-83 – R-87 as beta |

### Upgrade notes (from 0.20.1)
- No configuration changes. Optional: declare `[stranger_test]` (audience, missions) for a sharper stranger test.

## 0.20.1 (2026-11-25): what a newcomer met in the first hour; the waived 0.19.0 findings
Pre-release, not on PyPI. From the STW-016 stranger test (Gemini in Antigravity,
development/assessment/2026-11-25-stranger-test-v0.20.0-gemini.md); per Muiz, 2026-11-25: "yes write up and start
implement it". Tasks STW-033 and STW-037.

### Changed
- **`--summary` shows what failed and where**: up to two detail lines (file:row:column and the message) under each
 FAIL, INCOMPLETE and UNKNOWN result, and how many more there are. Every non-PASS result is still listed.
- **`steward check --rule R-xx`**: checks that rule's areas and prints its results with every detail; `steward
 report FILE --rule R-xx` prints the same focused view (an explicit `--format` keeps the full rendering).
- `steward check --format json --output FILE` writes the file and prints one line saying where, not the JSON.
- `steward init --paper` and `--for paper` add `[paper.main]` to an existing `steward.toml` and write a starter
 `paper/values.toml`; the LaTeX skeleton inputs the generated values. The paper quick start shows `values.toml`.
- `steward example` makes a first commit, so the example README's undo (`git checkout --.`) works.
- The benchmark contract template shows how to declare every leakage type (R-49).
- R-83 findings quote the cell (`'7-Sep' looks like a spreadsheet date`).

### Fixed
- README: version, rule count (80) and the rules table (R-79 – R-86).
- The generated values file names `steward paper values --write` (it named a flag that does not exist).
- The recipes and the benchmark guide start with `steward init --for …`; `steward data fetch` and `steward study
 add-input` are in the reanalysis recipe.
- R-75 with no study yet suggests `steward study new`; the research-review hint says how to install the skill.
- **AM1** (High, waived in 0.19.0): a requirements file is read as pip reads it: a byte-order mark is skipped, and an
 include, constraint, editable or local entry anywhere on a line refuses (also after another option).
- **AM2**: the missing-tag push sends the branch at the same commit in the same atomic push, with the checked tip as a
 lease, so a branch that moved (forward or back) since the check rejects it, tag included.
- **AM3**: a public tag is judged by its whole name (`varchive/refs/tags/v0.1.0` is not `v0.1.0`).
- **AM4**: the recovery command after a failed local record quotes the staging path.
- **The 0.20.0 release review** (STW-032, Gemini 4 Neon in Antigravity;
 development/assessment/2026-11-25-review-v0.20.0-30efa29.md, AN1 – AN11):
 - `data fetch` opens every file it reads or writes as a plain file with one link (a hard-linked `.part` or target,
 a FIFO or a folder refuses), writes every byte, refuses a transfer shorter than the size the server stated,
 restarts after a 416 on resume, and normalises the archive's md5 (ENA and Zenodo, upper case; ENA's empty slots
 keep md5s and sizes aligned) (AN1, AN8);
 - R-75 lists every sample finding (no cap at 50); a missing or linked matrix is its own finding with its path, and
 the sheet's findings stay (AN2, AN3); chromosome names are read from SAM's RNAME column, from every BGZF block and
 from the whole file (AN7);
 - `data fetch` and `study add-input` insert a new input after the existing inputs' own subtables (AN4);
 - R-84 accepts only this repository's run ledger, and one stale comparison of the latest pair makes the stage
 stale (AN5, AN6);
 - `count = "rows"` leaves out a TSV header; the worked example's paper says 25 samples (AN9);
 - R-85 and R-13 ignore headings in fenced code and YAML front matter; a fence closes only on its own marker; bold
 body text is not a heading (AN10, AN11).
- **The 0.20.1 re-verification** (STW-038, Gemini 4 Neon;
 development/assessment/2026-11-25-reverification-v0.20.1-35e2e4f.md, AO1 – AO3 and partial verdicts): `check --rule`
 always checks the rule's own areas and exits by that rule alone (AO1); code fences follow CommonMark (a one-line
 ```` ```code``` ```` is inline code; a fence closes only with the same marker, at least as long) (AO2, AN10, AN11);
 `init --paper` refuses a linked `steward.toml` before writing anything (AO3); a new study input is appended after
 every table, so no input's subtables change owner in any spelling (AN4); `.sam.bgz` reads RNAME (AN7); both public
 pushes carry the checked tip as a lease, so a branch rewound after the check is refused too (AM2); `report --rule`
 accepts lower case. The second re-verification (STW-039,
 development/assessment/2026-11-25-reverification-2-v0.20.1-43b1710.md) verified those and found AP1: `check --rule`
 crashed when the rule was not applicable; it now exits 0 for a rule that is not applicable.

### Known issues in 0.20.1
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| — | — | the 0.20.0 review's findings are fixed here; 0.20.1 itself has had no independent re-verification yet | treat R-83 – R-86 as beta |

### Upgrade notes (from 0.20.0)
- No configuration changes. `--format json --output FILE` no longer prints the JSON: read FILE, or drop `--output`.
- A values registry entry `count = "rows"` on a `.tsv` or `.tab` file now leaves out the header row: run `steward paper
 values --write` and check the number.

## 0.20.0 (2026-11-25): biology: public data, conventions, samples, data availability, a real worked example
Pre-release, not on PyPI. Per Muiz, 2026-11-25: "I agree with all the biology ideas" (B1 – B6) and "finish 0.20, we
will review it with codex later". STW-012, STW-022 and STW-023 were implemented by Codex in parallel and reviewed and
merged by the implementer. The independent release review (STW-032) is deferred by the owner and runs after the tag.

### Added
- **Fetch public data with provenance** (STW-011; `steward data fetch SOURCE:ACCESSION --study ID`): GEO series
 matrices and supplementary files, ENA/SRA runs, ArrayExpress files, Zenodo records and plain URLs, downloaded into
 the repository (resuming a partial download), checked against the archive's md5 and size where it publishes them
 (and `--sha256` when given), and recorded in the study with URL, retrieval date, size and sha256. A mismatch
 records nothing. The only command here that uses the network. See the [public data guide](docs/guides/public-data.md).
- **Conventions and sample metadata on study records** (STW-013, R-75): organism, NCBI taxon, coordinate base,
 chromosome naming (checked against BED, GTF, GFF and VCF files) and the identifier mapping table with its version;
 an input whose declared conventions differ from its study's fails. `[samples]`: required fields, allowed values,
 duplicates, and every matrix column in the sheet and the reverse, each finding with its file and row.
- **Data availability** (STW-014, R-85): a paper's data-availability statement must name every accession of the
 studies that list the paper.
- **A real public worked example** (STW-015; `steward example biology DIR`): GSE7621 (Parkinson's disease substantia
 nigra, 25 samples) fetched with its checksum, its samples checked, a pre-written differential-expression plan run
 with the standard library, the output tables under data contracts, and a short paper whose numbers come from the
 results; its README lists five ways to break it and what each check then says. Checked in CI.
- **Markdown papers**: R-13 reads Markdown headings for a venue's required sections and declarations.
- **Model records and cards** (R-86). Check weights and training study fingerprints, tie metrics to a recorded
 evaluation on the current splits, and publish [model cards](docs/guides/model-records.md) on the project site.
- **Table data contracts** (R-83). Check declared CSV, TSV, series matrices and differential expression tables for
 format errors, and compare matrix sample columns with a sample sheet. See the [data contracts guide](docs/guides/data-contracts.md).
- **Pipeline comparisons** (STW-023). Record agreement and disagreements between two runs, check current evidence for
 shadow stages with advisory R-84, and show agreement over time on the [project site](docs/guides/pipeline-comparisons.md).

### Known issues in 0.20.0
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| — | — | the independent release review of 0.20.0 (STW-032) has not run yet (owner decision) | treat the new rules R-83 – R-86 as beta |
| AM1 – AM4 | High – Low | carried from 0.19.0 (waived): see Known issues in 0.19.0 | fixed in 0.20.1 |
| — | Low | `steward data fetch` is tested against a fake archive; GEO was fetched for real once, ENA, ArrayExpress and Zenodo were not | fetch with `--dry-run` first |

### Upgrade notes (from 0.19.0)

- Study records gain optional fields (`[references]` organism, taxon, coordinate_base, chromosome_naming, mapping;
 `[inputs.references]`; `[samples]`; per-file size, md5 and url); existing records stay valid. In the study template,
 top-level keys (plan, results, papers) now come before the first table, where TOML needs them.
- Add `[[data.contract]]` entries to check selected tables. Projects without entries can keep their existing configuration.
- Set `shadow = true` in a stage's `[[stages]]` entry to enable R-84 for that stage.

## 0.19.0 (2026-11-25): ready to publish: licences, releases, delivery, tokens, onboarding
Pre-release, not on PyPI. Per Muiz, 2026-11-25: "yes lets start.. assign tasks to codex for parallel implementations..
go on with the 0.19 release". STW-008, STW-010, STW-017 and STW-018 were implemented by Codex in parallel and reviewed
and merged by the implementer.

### Added
- **Token use per task** (STW-018; `steward task start|done`, `steward tokens check|report`): usage read from
 selected Claude Code, Codex and Gemini CLI logs, per task, agent and model; budgets with warnings at 80 % and
 100 % (terminal, a Claude Code hook, the status line); cost from the spend prices; the largest tool outputs and the
 most-read files. See the [token guide](docs/guides/tokens.md).
- **Publish stable releases, keep development private** (model A, supervised by steward; `[publish]`, `steward release
 setup|publish|status`): each release tag is exported (public paths only; development records and the exchange
 never), private item IDs are removed from the changelog, the export is scanned (term lists without waivers, local
 paths, the licence gate), and it is committed as one clean commit with the public author in a staging clone, never
 the working checkout; pushed only with `--push`. `setup --mode open` plans a later move to open development
 (model B) without moving, rewriting or pushing anything.
- **Install channels** (`[[channel]]`, `steward channel use NAME stable|dev [--tag] [--yes]`, `channel status`):
 switch a tool between its public stable and private development source, and record which one is in use.
- **Licence governance from the first commit** (; `[licence]`, **R-79 – R-82**, `steward licence
 inventory|notices`, the `licence-compliance` skill in a new `licence` kit): the declared SPDX licence checked
 against LICENSE and the package metadata; every dependency's licence (License-Expression, classifiers, the licence
 field) judged by a policy profile for the distribution state (internal, network, public), unknown never a pass,
 weak copyleft passing with its obligation; copied or ported code declared in `third_party` or by
 `SPDX-License-Identifier:` / `Derived-from:` headers; advisory hints for undeclared ports; dated exceptions; current
 third-party notices or a CycloneDX SBOM for a public project; the lockfile change named on the commit; the release
 manifest records the inventory and is refused with an open licence FAIL or UNKNOWN; release notices carry a licence
 summary. The task template asks for the source of copied or ported code. Not legal advice.

- **Requests reach their receivers** (STW-008): `[exchange] peers` take a `ref` (read that branch whatever the peer's
 checkout shows) or a git `url` (fetched shallowly with the safe git settings); peers are also discovered from the
 machine registry; `steward session start` and `exchange status` list items waiting at peers and this project's
 items a peer has not received (from the receiver's committed ledger and receipt hash); R-53 reports, as advice, an
 outbox item with no receipt after `delivery_days` (14).

- **An interactive README for every project** (STW-010; `steward docs readme [--pypi]`): a generated block between
 markers in the project's README, with locally generated light and dark SVG badges (gate, last release, studies,
 open items), a card of what the project checks, a lifecycle diagram and study cards; prose outside the markers is
 kept; `--pypi` prints a variant without diagrams; R-69 reports a stale or missing block.

- **Onboarding from the stranger test** (STW-006): `steward init --for benchmark|reanalysis|paper|agents|licence`
 writes what a goal needs and ends with the first commands to run; a project with nothing configured is told where
 to start; the summary puts the results that need action right after the gate, and a broken `steward.toml` is said
 once, first; `steward --help` groups the commands; `steward study add-input` records a data source and fingerprints
 its files without editing the record; a task can name how its brief is run (`- **Run:**`).
- **Token cost, measured** (STW-009): `steward check --quiet` is one line when every gate is eligible and nothing
 needs attention; the summary counts the areas not configured instead of naming them; the README states the measured
 sizes, and a test keeps the first summary of a new project within budget.

### Fixed (the release review b142183 and its re-verifications b544d17, ebcf843, f9beeac, e3e2847, c268cd2, 87063e2 and e5e903d)
Review: development/assessment/2026-11-25-review-v0.19.0-b142183.md (AF1 – AF19); re-verifications:
development/assessment/2026-11-25-reverification-v0.19.0-b544d17.md (AG1 – AG5) and
development/assessment/2026-11-25-reverification-v0.19.0-ebcf843.md (AH1 – AH3) and
development/assessment/2026-11-25-reverification-v0.19.0-f9beeac.md (AI1 – AI4) and
development/assessment/2026-11-25-reverification-v0.19.0-e3e2847.md (AJ1 – AJ3) and
development/assessment/2026-11-25-reverification-v0.19.0-c268cd2.md (AK1 – AK6) and
development/assessment/2026-11-25-reverification-v0.19.0-87063e2.md (AL1 – AL4). The seventh,
development/assessment/2026-11-25-reverification-v0.19.0-e5e903d.md, left AM1 – AM4 open; Muiz waived them for this
release under Article VI (DECISIONS.md, 2026-11-25), and they are listed under Known issues.
- **Publishing, model A** (AF1 – AF6, AG1, AG2): the staging clone is a folder of its own under `.steward/` (never
 `.steward` itself, the checkout or a link; its `.git` is a folder of its own); local git runs without inherited
 variables, system or user configuration, signing or an attributes file, and refuses a staging configuration that
 holds anything steward did not write (filters, drivers, push URLs, rewrites); the staged tree must equal the scanned
 export, file modes included (each export keeps its own); every local staging branch (also with an unborn HEAD) must hold
 only releases steward built or sent; `--push` re-exports and re-scans, requires the effective push URL to be `[publish] remote`, and,
 in one lookup before any local ref changes, refuses when the public tags or branch cannot be listed or fetched (no
 evidence is never read as none) and when the branch moves while it is read (the tags are listed between two
 readings of the same tip); a refusal or failure before the push restores every staging ref (or says which could
 not be), and once the push succeeded the release's local commit and tag are kept; it sends
 exactly one new commit with its tag atomically: on the public tip, or, for the first publication, with no parent;
 it sends only a missing tag when the public branch already holds the release, and refuses a release that is already
 public or not newer than every public release, by semantic-version precedence (build metadata ignored); a tag that
 is not a semantic version (SemVer 2.0.0, ASCII digits, no leading zero in a pre-release number) stops the push, since release order cannot be checked; the commit it reports is the one sent; `release status` counts a release
 as pushed only when steward recorded sending it, and lists every development tag not sent. The configured records
 root and term lists are never exported; private item IDs and terms in file paths or contents refuse (no part of a
 private path is printed: the licence gate runs only once none is left to name, and its own findings are screened
 by the same term lists, or all withheld when a list cannot be used); non-text files need `[publish]
 binary`. The licence gate judges exactly the published files at public strictness (a LICENSE and current notices
 among them), by the tag's own `[licence]` table when it has one (published or not), else the working one; a tag whose
 `steward.toml` cannot be listed or read refuses; INCOMPLETE
 refuses like FAIL and UNKNOWN.
- **Network** (AF6, AH2): only `release publish --push`, `exchange pull`, `exchange status --fetch`, `exchange
 announce` (for a consumer declared by URL), `paper citations --fetch` and `channel use --yes` (an install you ask
 for) reach the network; staging, `release status`, `session start`, `check` and numbering new exchange items never
 do. Numbering with a URL peer uses the IDs recorded at its last pull, and refuses until there is one; a pull whose
 ledger cannot be verified marks that peer's record unverified (numbering refuses; its IDs come back at the next
 verified pull), and a malformed record refuses with how to restore it (AI2).
 `exchange announce` numbers all its notices once, one per distinct consumer, before it marks anything shipped
 (AI4, AK5).
- **Licences** (AF7, AF9 – AF12, AG3): an unreadable lockfile or a nameless package entry is never an empty inventory;
 a locked package needs a version, as text (a requirements line pinned with `==`; an include (`-r`, `-c`, also `-rFILE`), editable
 or local entry refuses; a release notice then says the inventory is unavailable, never a count), and installed metadata of exactly that version; an exception covers only its
 exact licence (`-only`, `-or-later` and `WITH` clauses differ) and scope; a third-party declaration never hides a conflicting header; `WITH` needs an
 exception identifier; summaries keep an `AND`'s copyleft; a notices line must match name, version and licence
 exactly; a linked environment (any folder its pattern passes through, never expanded beneath a link), distribution folder or term list is a problem, never a clean result; an unreadable committed lockfile is
 noted separately.
- **Paths without links** (AF12, AF15, AF18, AG5): metadata, term lists (also for the site and README), policy files,
 the approval queue and `steward.toml` appends are read and written inside the repository without following links;
 a refusal carries its reason, so an absent folder is absent evidence and a linked one is refused; `init --for` and
 `release setup` exit with an error on a linked `steward.toml`, before reading or writing anything.
- **Exchange** (AF13, AG4): a receiver's ledger counts only when its genesis names the exchange ledger and the
 receiver's repo_id; a malformed receiver configuration makes that peer unchecked.
- **Token reports** (AF14): by design they show numbers, model names and files relative to the repository; files
 outside it, log paths and session IDs are not shown (logs by number, sessions by a short hash), and a path or model
 name that holds a private term is withheld. Contents never leave the logs.
- **Also:** the open-development plan scans whole commit messages and changed paths (a merge against its first
 parent) and says it does not read file contents (AF16, AH3); README fences (AF17); `check --quiet` never hides delivery or upgrade advice (AF19); one changelog
 section per version, with its known issues (AF8).

### Changed
- `steward authorize prepare policy.change` takes the object R-33 checks when `--object` is left out and refuses a
 different one, showing both; `steward authorize sign` says whether a policy payload still matches R-33 before the
 key prompt.

### Known issues in 0.19.0
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| U9 | Low | a response whose binding is malformed is still received (R-53 flags it; nothing is imported) | read R-53 after a pull |
| R3 | Low | `session close --end` takes a process with the lock file open as its holder | stop toolkit processes yourself when in doubt |
| R7 | Low | an inbox item received before 0.9.0 has no receipt hash and cannot gain one | R-54 lists them as unverified |
| AM1 | High | a requirements-file include hidden behind a byte-order mark, or after another option on the same line (`--find-links. -r x.in`), is read as no packages: R-80 can PASS on an empty inventory and a release notice can say `Dependencies: 0` | declare `uv.lock` or `poetry.lock` as `[licence] lockfile`, or a requirements file with one `name==version` per line and no includes |
| AM2 | Medium | `release publish --push` when the public branch already holds the release (only the tag is sent): a branch that advances with a newer release after the check does not stop the tag | publish releases only through steward, one at a time |
| AM3 | Medium | a public tag name that contains `refs/tags/` (e.g. `varchive/refs/tags/v0.1.0`) is ordered by its last part | do not create such tags in the public repository |
| AM4 | Low | the recovery command printed after a failed local record is not quoted for a staging path with spaces | quote the path when you run it |
| — | Low | `release publish --push`: a newer tag pushed to the public repository by someone else without moving its branch, after steward listed the tags, is not seen (the release branch itself cannot move: a non-fast-forward push is rejected) | publish releases only through steward |
| — | Low | token reports: no single regression covers every private marker with numbers in all three log formats (each is covered separately) | — |
| — | Low | the token report's "input" count includes cached reads; HTTPS and SSH peer URLs and live agent hooks are tested only with local fixtures | read the cache columns; check a URL peer once by hand |

### Upgrade notes (from 0.18.0)
- Leave out `--object` when preparing a policy change, or pass the exact `R-33.object` value.
- New rules R-79 – R-82 are NOT_APPLICABLE until `[licence]` is declared; R-82 is advisory. The default gate now names
 68 rules.
- `--summary` counts the areas that are not configured (`--all` still names them).

## 0.18.0 (2026-11-25): research records, briefs, charts, and a new face
Pre-release, not on PyPI. Per Muiz, 2026-11-24: "yes go on.. we need those fixed first..", for, 
and; and "I like your ideas.. add them all according to suggestions as well as my notes on them. Also do
the branding changes. Include all of them in 0.18".

### Added: research records and agentic tooling
- **Study records** (`[studies]`, **R-75**, `steward study new|list|show|fingerprint`): one file per study (a
 reanalysis, an experiment, a claim and its plan) with its inputs (accessions, retrieval dates, file fingerprints),
 references (genome build, annotation release, identifier namespace, database versions), tools, plan, results, the
 papers that cite it and the studies it builds on. R-75 fails a missing or changed file; makes every dependent study
 stale and names the papers citing them; lists the same input recorded by two studies; and, with `consistent`,
 reports studies that disagree on references.
- **Research-direction records** (`[research]`, **R-76** advisory, `steward research new|list`): literature reviews,
 novelty maps (nearest prior work, including the group's own), gap and flaw lists with decisions, and dead-end
 reviews (negative results, options with evidence, the decision). R-76 reports stale reviews (`stale_days`),
 contributions without their nearest work, and undecided gaps and dead ends. The **research-review** skill (a new
 `research` kit) says how to fill them; novelty stays the human's call.
- **Dispatch briefs** (`steward task brief TASK --for codex|gemini|claude|generic`, `steward task template`): a task
 file becomes a self-contained prompt with the repository state and the agent's conventions; it passes the term
 lists first. Five templates: review, reverification, literature-review, novelty-check, figure-check.
- **Runs compared and charted** (`steward diff runs [--label GLOB] [--svg FILE] [--metric duration|memory]`), and the
 project site's runs page draws the last 25 runs. New site pages: **studies** (study cards) and **research**.
- **Citation records** (optional per paper, `[paper.NAME] citations`, **R-77**, `steward paper citations NAME
 [--fetch]`): each DOI (Crossref) or PMID (PubMed) resolved once and its title recorded; R-77 fails a cited title
 that is not the recorded one. Checks never use the network.
- **Evaluating language models** (`[llm_eval]` in a benchmark contract, **R-78**): a study (group) in both tuning and
 test fails, as does a model judging itself; test cases public before a candidate's training cutoff, unknown cutoffs
 and prompts outside a `[[frozen]]` set are reported.

### Added: the new face
- The README, rebuilt: a hero diagram, an animated terminal demo, "what it catches", the two halves (agentic
 engineering, research and development), a lifecycle diagram, kits, collapsible commands, rules and roadmap.
- The user guide: a landing page with cards per audience, **Recipes** (tabs per job), **Works with** (skill
 libraries, workflow engines, data versioning), the research-records guide, light and dark themes, Mermaid diagrams.
- PyPI metadata: a one-line description, keywords, classifiers and project links, and a PyPI page (`docs/pypi.md`)
 whose images use absolute links.

### Added: adopter feedback
- **Superseded and withdrawn received items**: a received item that is still open can be closed as
 `steward exchange state ID superseded --by NEW-ID` (another received item from the same sender, with its receipt) or
 `withdrawn --note WHY`; `respond` takes both too. Its file may then be removed: R-53 accepts the missing file and
 any response to it, and the ledger keeps the receipt with the file's hash. `exchange status` lists such an item as
 "(file removed)".
- **Term lists before receiving**: `steward exchange receive` and `pull` check an incoming item against
 this project's own R-07 term lists and local-path check, for the path it would have in `inbox/`. On a hit the item
 is refused, the ledger is unchanged, and the lines are named (a private list's term never is). `--allow-terms` takes
 it anyway and records that in the receipt. In a pull, a refused item never stops the others.
- **The furthest observation**: `exchange status` shows, for this project's own items, the state furthest
 along the lifecycle that the receiver reported (a release notice's `shipped` beats a later response's `accepted`),
 and the latest one too when it differs (`observed_latest` in `--json`).
- **Pin callers by reference**: `[[pin]] references = [...]` names the folders or loader scripts that
 tell this pin's callers apart when versions share one import name; `callers = "module" | "references" | "both"`
 (default: references when set, else module); `ignore_callers = [globs]` for finished records kept as evidence
 (listed, not blocking). An unreadable file still blocks eligibility. `steward pins status` names the rule that found
 each caller.
- `steward check --help` names the machine-registry opt-out (`STEWARD_NO_REGISTRY=1`; `[storage.clean] registry =
 false`).
- `steward audit progress` lists, for each peer checked out on this machine, the items its committed outbox addresses
 here that are not received yet (found in the Progress Audit of 2026-11-24).

### Fixed (the final review, 72ed51c)
Review: development/assessment/2026-11-25-review-v0.18.0-72ed51c.md (task STW-005; AE1 – AE15, all fixed; then the
implementer's own review, per Muiz: "if errors, then do review yourself").
- **AE1, AE5:** study, research and citation records, cases files, plans and the runs ledger are read only inside the
 repository and never through a link at any component; the site's studies and research pages also refuse records in
 a sealed dataset.
- **AE2:** the site scans record values as written, before Markdown, HTML or SVG escaping can hide a protected term.
- **AE3:** R-78 never passes on unusable evidence: no test cases, no candidate model, cases without a group or ID, a
 case recorded twice with different splits or groups, dates with trailing text; duplicate rows count once.
- **AE4:** titles compare by their words in any script; an empty title never matches.
- **AE6:** a study's plan is fingerprinted (`plan_sha256`); a changed or missing plan makes its dependants and their
 papers stale.
- **AE7:** `study fingerprint --write` never writes into a comment, never overwrites a digest, checks every write by
 reading the record back, and says which digests it could not write (exit 65).
- **AE8:** records made from a template are drafts (`status = "draft"`, R-76.draft) until filled; the dead-end template
 holds no decision.
- **AE9:** R-77 checks the entries the manuscript cites, including a DOI or PubMed URL; a citation without a
 bibliography is reported.
- **AE10:** citation records are written with every control character escaped and read back before writing; a fetch
 that leaves an identifier unresolved exits 65.
- **AE11:** R-78 accepts the prompts only when their `[[frozen]]` set is recorded and intact (R-63's verdict).
- **AE12:** a brief is refused when its screen cannot run (invalid configuration, unusable term lists); line waivers
 never apply to it.
- **AE13:** `--output` and `--svg` never write through a link, and a brief never overwrites its own task file.
- **AE14:** every file R-75, R-77 and R-78 rely on is an input of the verdict's digest.
- **AE15:** the pages describe R-78 as exposure by date (a cutoff is the provider's statement) and R-76 as advisory
 for the default gate.

### Fixed (the 0.18.0 review, 02a6f80)
Review: development/assessment/2026-11-24-review-v0.18.0-02a6f80.md (task STW-001; AB1 – AB11). Re-verification:
development/assessment/2026-11-24-reverification-v0.18.0-6430a12.md (task STW-002; AB3, AB5, AB10, AB11 verified; the
rest completed in the second pass below).
- **AB1:** the caller scans take each file's kind from git's index and read it without following links: a tracked
 file replaced by a folder or a link, or reached through a linked folder, makes the evidence unavailable (never "no
 callers"); a submodule's gitlink is left out by its index mode.
- **AB2:** a pull screens a response before importing this project's own original from the peer's inbox, and the
 original at its outbox path: a refused item writes nothing.
- **AB3:** recovering the receipt of an item left in `inbox/` without a state passes the same screen.
- **AB4:** an item ID that matches a private term is withheld from the refusal.
- **AB5, AB6, AB9:** one criterion decides whether a received item's file may be gone: a hashed receipt; a history
 ending superseded or withdrawn (or closed right after); a superseded item's replacement received from the same
 sender. The command's advice, R-53, `exchange status`, a later receive and `state ID closed` after the removal all
 use it. Only received requests, defects, feedback and questions can be superseded or withdrawn.
- **AB7:** a response to a removed item must name, in its Answers binding, the bytes the receipt recorded.
- **AB8:** an item holding a NUL byte anywhere is refused, with or without a privacy policy (stricter than R-07,
 which skips such a file as binary and checks nothing).
- **AB10:** the audit lists a configured peer's waiting items even before anything is received from it.
- **AB11:** the pins guide and the upgrade note describe reference-only pins and `ignore_callers`.
- R-54 compares the ledger's UTC times with today's UTC date: in the hours when the local date was still a day behind
 UTC, every fresh receipt was reported as `R-54.future_date` (found by the test run of this fix pass).

### Fixed (the re-verification, 6430a12)
- **AC1:** a tracked link replaced by a regular file is scanned; a genuine link is still not followed. The module
 scan reads with universal newlines (CRLF and CR files are callers too).
- **AC2:** a FIFO or any other special entry in place of a caller is unavailable evidence, opened without blocking.
- **AC3:** a response left in `inbox/` without a receipt is screened before anything is imported for it.
- **AC4:** a chain of replacements stays valid as each is removed: a replacement that was itself removed by the same
 test counts.
- **AC5:** a response to the item without an Answers binding keeps its file (the command says so; R-53 agrees).
- **AC6:** `respond` uses the inbox state machine: a received response or release notice cannot be superseded or
 withdrawn, by either command.
- **AC7:** R-53 checks a response's binding in the file it parsed, so a renamed response is a `name_mismatch`.
- The partial verdicts: an ID matching any private term is withheld wherever its list applies (AB4); a receipt digest
 must be exactly 64 lowercase hex characters (AB6).

### Fixed (the second re-verification, 80fd6af)
Re-verification: development/assessment/2026-11-24-reverification-v0.18.0-80fd6af.md (task STW-003; AC1 verified).
- **AD1:** a pull refuses a NUL byte in a response or in the original it would import before anything is written,
 with or without `--allow-terms`.
- **AD2:** a peer code that matches a private term is withheld from every line a pull prints.
- **AD3:** the removal test gets the same evidence everywhere: only valid items named by their ID count as present.
- **AD4:** a chain of replacements is walked iteratively, so its length is unbounded; a cycle fails.

### Changed
- **Y10 dropped** (Muiz, 2026-11-24: "forget about the security and code of contact. I dont want it"): no private
 security or conduct contact is listed. Security reports go through GitHub's private vulnerability reporting (enabled
 with the public release); conduct reports go to the maintainer through GitHub.

### Known issues in 0.18.0
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| U9 | Low | a response whose binding is malformed is still received (R-53 flags it; nothing is imported) | read R-53 after a pull |
| R3 | Low | `session close --end` takes a process with the lock file open as its holder (the system does not say which process holds a flock) | stop toolkit processes yourself when in doubt |
| R7 | Low | an inbox item received before 0.9.0 has no receipt hash and cannot gain one | R-54 lists them as unverified |

The JOSS draft's author list, affiliations and acknowledgements are left for the maintainer.

### Upgrade notes (from 0.17.0)
- `exchange receive` and `pull` now refuse an item that hits your R-07 term lists. If a pull reports one, ask the
 sender to re-file it, or take it with `--allow-terms` and then supersede it.
- `exchange status --json`: `observed` is now the furthest observation, not the last one; the last one is in
 `observed_latest` when it differs.
- Without `references` or `ignore_callers`, pins behave as in 0.17.0, except that a tracked file now a folder or a
 link counts as unreadable evidence.
- New rules R-75, R-77 and R-78 are NOT_APPLICABLE until `[studies]`, a paper's `citations` or a contract's
 `[llm_eval]` is declared; R-76 is advisory. The default gate now names 65 rules.

## 0.17.0 (2026-11-24): pinned-dependency retirement
Pre-release, not on PyPI. Per Muiz, 2026-11-24: "Yes.. also go for deprecated soon tag as well.. start 0.17", for
. Review: development/assessment/2026-11-24-review-v0.17.0-70599e1.md (Z1 – Z10; the five high findings and
the medium ones fixed in one pass).

### Fixed (the 0.17.0 review)
- **Z1:** a retirement plan refuses links and overlaps with git, the toolkit's records, the keep folder, another pin or
 a protected record; the kept files are written inside the held keep folder and read back.
- **Z2:** the plan is recorded (`retiring`) before anything is removed; an interruption shows in R-73 and
 `steward pins retire NAME --resume` finishes the same plan.
- **Z3:** the approval signs the whole plan (artifact path and bytes, every install path and file, the keep folder);
 R-33 must pass before a retirement.
- **Z4:** one pins command at a time; each path is removed through its held parent only while it is what the plan
 recorded.
- **Z5:** the pins ledger records the approval's nonce, so its use is not lost if the authorization ledger moves.
- **Z6, Z7:** callers always count; a missing `module` or unreadable evidence blocks eligibility; multi-name imports
 are found; a protecting pin needs an `after:` condition; `superseded_by` needs the newer pin's artifact present.
- **Z8:** restore needs a `check_command` and counts only when the commands pass (no check after a failed install);
 the artifact path is quoted.
- **Z9:** R-73 checks every pin retired in the ledger, also after its declaration is removed or its name reused.
- **Z10:** every removed entry (files, links, folders) is recorded; restore names what git can and cannot recover.

### Added
- **Pinned dependencies**: `[[pin]]` (package, version, artifact, its import `module`, the `install`
 paths, the records it `protects`, `retire_when` conditions, an optional `deprecated` stage, restore commands).
 States: active → **deprecated** (still installed, reported while imported) → retire-eligible (computed) → retired.
- **`steward pins status`** (each pin's state, why, and the object a retirement approval signs), **`steward pins
 retire NAME --authorization TAG`** (a single-use signed `pin.retire` approval for that pin, version and artifact;
 the artifact, a manifest and its checksum are kept in `pins/retired/<name>/` and verified before the install paths
 and the original artifact are removed; every removed path is recorded with its digest in `development/pins.jsonl`),
 and **`steward pins restore NAME`** (from the kept artifact; runs the pin's install and check commands; prints the
 `git checkout` for the removed version-specific code).
- **R-73 `pins.records`** (in the default gate): a pin's artifact is present and matches; a retired pin's kept
 artifact is present and unchanged; the records it protects exist. **R-74 `pins.retirement`** (advisory): deprecated
 pins still imported, and eligible pins.
- The recommended retirement policy in the `steward.toml` template, and the guide "Retire a pinned dependency".

### Fixed (the open known issues, before the tag; Muiz: "Try fixing those first")
- **Y5:** every action is pinned by commit and runs on Node 24 (`actions/setup-python` v6.3.0 in the Action;
 `actions/checkout` v5.1.0 and `actions/upload-artifact` v7.0.2 in the guide).
- **Y7:** the plugin installs the curated `plugin/` payload (the skills, the manifest and the licence), generated by
 `tools/build_plugin.py` and checked current by the tests.
- **X5, W9, V5:** a registration reads the registry through its held folder, creates that folder without a path-based
 `mkdir`, and treats a registry with any non-string entry as empty.
- **W4:** an unreadable sprint ledger is named in the audit. **V7:** the cleanup ledger's lock and chain are taken before
 anything is deleted. **V15:** any task state before the sprint's opened record is reported. **U5:** a received item
 is kept only for exactly its receipt. **U7:** a backtick opener whose info string holds a backtick is not a fence.
 **U15:** a lock in `--dist` is read only with no link below the folder. **R4:** a cache replaced meanwhile is left
 aside, never renamed back.

### Fixed (the follow-up review of these fixes, e974326)
Review: development/assessment/2026-11-24-review-v0.17.0-fixes-e974326.md (AA1 – AA9; the four high findings and the
medium ones fixed).
- **AA1:** `steward pins retire NAME --resume` needs the signed approval of the recorded plan (same object, same
 nonce) and R-33 to pass; a nonce the interrupted run had not recorded as used is recorded then.
- **AA2:** resume checks the kept artifact before removing anything more.
- **AA3, AA5:** a folder is moved aside under a name only its plan uses, checked there against the planned entries,
 then removed; a changed folder is left aside; an interrupted removal finishes from the aside folder. Unreadable
 trees and entries other than files, links and folders refuse the plan.
- **AA4:** overlaps are compared as normalized paths, and the keep folder never lands on another pin or a protected
 record.
- **AA6:** R-74 is UNKNOWN when callers cannot be told. **AA7:** restore calls a file recoverable only when git holds
 its removed bytes, and quotes the paths. **AA8:** an unreadable registry keeps cleanup's `shared` confirmation.
 **AA9:** the plugin build and its freshness check refuse links.

### Known issues in 0.17.0
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| Y10 | Medium | the private security and conduct contacts are to be chosen by the maintainer before the public release | — |
| U9 | Low | a response whose binding is malformed is still received (R-53 flags it; nothing is imported) | read R-53 after a pull |
| R3 | Low | `session close --end` takes a process with the lock file open as its holder (the system does not say which process holds a flock) | stop toolkit processes yourself when in doubt |
| R7 | Low | an inbox item received before 0.9.0 has no receipt hash and cannot gain one | R-54 lists them as unverified |

The JOSS draft's author list, affiliations and acknowledgements are left for the maintainer.

### Upgrade notes (from 0.16.0)
- None required: without `[[pin]]`, R-73 and R-74 are NOT_APPLICABLE. The default gate now names 62 rules.

## 0.16.0 (2026-11-24): public-beta preparation
Pre-release, not on PyPI. Per Muiz, 2026-11-24 ("Yes", to starting the public-beta preparation). Nothing is published:
making the repository public, PyPI, Zenodo and marketplace listings remain the owner's D3 decision. Review:
development/assessment/2026-11-24-review-v0.16.0-32e774c.md (Y1 – Y14; the two high findings and the documentation
findings fixed).

### Fixed (the 0.16.0 review)
- **Y1:** the Action installs the toolkit from a runner folder, in isolated mode, into its own environment, with no
 expression in shell source.
- **Y2:** the report goes to a fresh runner folder outside the checkout (output `report`); no report input.
- **Y3:** `final` must be `true` or `false`; output writes fail the step; `eligible` is documented as absent on setup
 failure.
- **Y4, Y6, Y11:** the guide says what a pull request can change in the gate and how to make the policy binding, what
 the report and log contain and how to upload the report, and how the pre-commit hook is set up and when it blocks.
- **Y8:** the scrub check covers `CITATION.cff` and `pyproject.toml`; a test checks its inventory.
- **Y9:** the README, the principles and the paper say what is enforced (controlled operations, declared values,
 recorded runs, scanned contents), not more.
- **Y12, Y13, Y14:** the bug template's name; an `Unreleased` heading; the dev setup command; checkout-only tests skip
 in a source archive; the JOSS file is marked a draft with the current criteria.

### Added
- **Community files:** `CONTRIBUTING.md` (a failing test first; generic only; plain language; a response promise of
 7 days, 3 for security; how AI-written parts are declared), `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1),
 `SECURITY.md` (private vulnerability reporting; what counts), issue templates (bug, with a false-PASS box; feature)
 and a pull-request template.
- **The principles page** (`docs/principles.md`): the rules every check keeps, for users who do not adopt the
 constitution.
- **A GitHub Action** (`action.yml`): installs the toolkit at the action's own version, runs
 `steward check --gate …` (`final` for submissions), writes the full report, and fails unless the gate is ELIGIBLE.
- **pre-commit hooks** (`.pre-commit-hooks.yaml`, id `steward-check`).
- **The Claude Code plugin and marketplace manifests** (`.claude-plugin/`): the skills as a plugin.
- **The tagline** in the README, and the guide "GitHub Action, pre-commit and the plugin".
- **A JOSS draft** (`paper/paper.md`, `paper/paper.bib`): summary and statement of need; the author list,
 affiliations and acknowledgements are left for the maintainer.

### Known issues in 0.16.0
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| Y5 | Medium | the Action uses `actions/setup-python` at a moving major tag (Node runtime unverified on today's runners); a commit-SHA pin needs a hosted smoke test | pin the Action itself to a reviewed tag or SHA |
| Y7 | Medium | the plugin marketplace fetches the whole repository, internal development records included; a curated payload comes with the public release | use the plugin only inside adopting projects |
| Y10 | Medium | the private security and conduct contacts are to be confirmed by the maintainer before the public release; GitHub's private reporting is enabled then | — |

The known issues of 0.15.0 still apply (X5 and the partially verified notes, R3, R7). The Action's check step is run
locally by the tests; the Action, the pre-commit hook and the plugin have not yet had a live run on GitHub or in
Claude Code.

### Upgrade notes (from 0.15.0)
- None required.

## 0.15.0 (2026-11-24): the 0.14.0 known issues
Pre-release, not on PyPI. Per Muiz, 2026-11-24: "keep working on your next thing". Review:
development/assessment/2026-11-24-review-v0.15.0-0442dbd.md (X1 – X7; the two high findings and X3, X4, X6, X7 fixed).

### Fixed (the 0.15.0 review)
- **X1:** R-42 reports a declared lock the manifest could not hash (`R-42.lock_unavailable`), never a match.
- **X2:** `session close --end --dry-run` scans the text it prints exactly; hash-bound allowances apply only to it.
- **X3:** a cleanup plan from an older version is refused (write a new plan); no partial deletion is recorded for it.
- **X4:** the audit shows a section it could not gather as unavailable, never as empty, and rendering changes nothing.
- **X6:** an ID in indented code is an example, not delivered work.
- **X7:** one peer that cannot be resolved no longer hides the others from the shared-use check.

### Fixed (the known issues of 0.14.0)
- **W4:** the audit names a section it cannot gather and an unusable sprint, and survives malformed peer tables and
 mixed timestamps.
- **W8:** the timeline page takes its rows and its digest from one read of the milestones file.
- **W9:** the machine registry is written inside its folder, held without links (lock, temporary file, replacement).
- **The partially verified notes:** V5 (malformed peer tables), V7 (the cleanup ledger must be writable before any
 deletion; partial deletions are recorded by entries as well as bytes), V9 (one verified exchange read), V15 (task
 states need the sprint's opened record), U5 (only the intended ledger entry keeps a file), U7 (CommonMark fences),
 U9 (a malformed binding or a missing original imports nothing), U14 (the `--end` preview leaves hash-bound
 allowances to the final check), U15 (locks read only without any link), S9 (no fragments as remedies), R4 (the
 session cache stays held while it is moved; restored only into an empty name).

### Known issues in 0.15.0
| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| X5 | Medium | a registration reads the registry by path after locking its held folder, so a folder swapped meanwhile can mix two registries | keep the config home a plain folder |
| (notes) | — | partially verified: W4 (a sprint ledger read error drops the pending section), W9 (the folder is created before the guarded walk; links are resolved), V5, V7 (the append lock is not tried before deleting), V15 (a state before a later opened record), U5, U7 (opener info strings), U9, U15 (the dist fallback), R4 (restoration race) | see the review |
| R3 | Low | `session close --end` takes a process with the lock file open as its holder (the system does not say which process holds a flock) | stop toolkit processes yourself when in doubt |
| R7 | Low | an inbox item received before 0.9.0 has no receipt hash and cannot gain one | R-54 lists them as unverified |

### Upgrade notes (from 0.14.0)
- None required. Cleanup plans written by 0.13 or 0.14 lack an entry count; write a new plan before `--apply`.

## 0.14.0 (2026-11-24): the 0.13.0 known issues, the Progress Audit
Pre-release, not on PyPI. Per Muiz, 2026-11-24: "Yes fix and implement these." Review:
development/assessment/2026-11-24-review-v0.14.0-1ea76b2.md (W1 – W9; the three high findings and W5 – W7 fixed).

### Fixed (the 0.14.0 review)
- **W1:** the audit runs its gate checks with signature verification read-only (unavailable evidence, no writes).
- **W2:** another checkout's claims (version used, areas, notice states) are shown apart from this project's records,
 only from a verified ledger, and not at all when two checkouts claim one code.
- **W3:** every string of the audit passes the term lists and the local-path check; errors name their kind, never
 their text.
- **W5:** the project's own version is told from the toolkit's; one-way notices and this project's own open requests
 are counted.
- **W6:** the skill gathers its evidence without registering the checkout (`STEWARD_NO_REGISTRY=1`).
- **W7:** timeline titles on the documentation site are shown as text (Markdown and HTML punctuation escaped).

### Added
- **The Progress Audit:** say "Progress Audit" to an agent with the `progress-audit` skill (new `[manage]` bundle:
 `--kits core,manage`). `steward audit progress [--json]` gathers the evidence, read-only: where the project is, its
 use by other projects (filed items by kind and version, open items, days to ship, notice states, versions used and
 areas configured), pending work (items, signatures, milestones, sprints) and reach (what a new adopter finds or
 misses). The skill ranks improvements and offers a sprint with sign-ahead or sign-later advice.
- **The documentation site's timeline page** (opt-in `"timeline"`): milestone titles, kinds, due dates and outcomes.
- `steward init` registers the project in the machine registry (opt-out as for `check`).

### Fixed (the known issues of 0.13.0)
- **V5:** registry updates are serialised; a malformed registry reads as empty; shared use is also found through
 `[exchange]` peers, links one level down and project-relative cache settings.
- **V7:** a partly failed deletion is recorded with what it removed; the cleanup plan and ledger are written without
 links.
- **V9:** the timeline uses final checks for submissions, preprints and releases (or as a milestone says); a broken
 exchange ledger is unavailable evidence; R-70 counts only valid item files.
- **V14:** `sprint start --watch` waits for a future window and sleeps while nothing can start; without `--watch` it
 returns at once with the reason.
- **V15:** R-71 binds a sprint's ledger to its file and plan and checks each task's transitions; R-72 needs the current
 report and every declared done command recorded with exit 0.
- **The partially verified 0.12.0 notes:** U5 (every create-then-record path keeps a file whose state reached the
 ledger), U6 (a 0.12 chain of a linked original is restored), U7 (retries observe only after the receipt check; fences
 close with their own marker), U9 (legacy receipts need a verified peer chain; a bound response must name the
 original's bytes), U14 (`session close --end`), U15 (every recorded file; repository locks without links), S9 (the
 reference lists each code's remedy), R4 (the session cache is moved aside before removal).

### Known issues in 0.14.0
All are required tasks of the next release.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| W4 | Medium | a peer `[exchange]` table with wrongly typed fields or mixed timestamps can stop the audit; a sprint with an invalid plan is left out of "pending" silently | run `steward sprint check` on each sprint |
| W8 | Medium | the timeline page parses and hashes its source in separate reads | rebuild the site if the milestones file changed meanwhile |
| W9 | Medium | the registry writer's parent folder and temporary file are not guarded against links | keep the config home a plain folder |
| (notes) | — | partially verified: V5 (mixed-type registries; malformed peer tables), V7 (an unwritable ledger opened after deletion; zero-byte partial deletions), V9 (a second exchange read), V15 (state without an `opened` record), U5 (any later state counts as the append), U7 (fence length), U9 (malformed `Answers` during import), U14 (the preview scan), U15 (manifest lock reads), S9 (fragments of dynamic messages as remedies), R4 (the cache name window) | see the review |
| R3 | Low | `session close --end` takes a process with the lock file open as its holder (the system does not say which process holds a flock) | stop toolkit processes yourself when in doubt |
| R7 | Low | an inbox item received before 0.9.0 has no receipt hash and cannot gain one | R-54 lists them as unverified |

### Upgrade notes (from 0.13.0)
- None required. To use the Progress Audit, install the skill: `steward init --skills.agents/skills --kits core,manage`
 (it never overwrites existing files).

## 0.13.0 (2026-11-24): storage cleanup, milestones and the timeline, supervised sprints
Pre-release, not on PyPI. Per development/design/RELEASE_v0.13.0_SPEC.md, on Muiz's decisions of 2026-11-24 ("go for
0.13 after codex review and tagging 0.12"; "yes use the recommended answers"). Review:
development/assessment/2026-11-24-review-v0.13.0-1677b00.md (V1 – V15; the nine high findings and V8 fixed in one pass).

### Fixed (the 0.13.0 review)
- **V1 – V4, V6 (storage cleanup):** `--apply` deletes only what a fresh scan still finds as planned, and shows the
 real target; a folder whose contents changed is skipped; deletion reaches its parent without links and never crosses
 a nested mount; ledgers, registered artifacts, sealed data, frozen files and recorded run outputs anywhere beneath a
 location keep it; any home folder and anything overlapping a shared cache are kept; an active run's outputs or a
 broken run ledger keep a folder; when some of your own processes cannot be inspected, deletion needs `proceed`;
 other projects' use is read afresh. A broken cleanup ledger refuses before anything is deleted (part of V7).
- **V8:** a milestone whose tasks cannot be read is not ready; R-70 reports `R-70.no_board`.
- **V10 – V13 (sprints):** a sprint id is never a path, and the file's id must match; a reused worktree must be that
 task's own on its own branch; uncommitted work is never done, and done names the checked commit; one dispatcher per
 sprint, and work an ended dispatcher left is marked failed; acceptance checks stop with the sprint and the window,
 and nothing starts after a stop.

### Added
- **Project storage cleanup** (`steward storage scan`, `clean --plan`, `clean --apply`): this project's temporary
 storage on every disk (toolkit and Python caches, build and docs by-products, declared folders, link targets, and
 shared user caches listed only), with its volume, size and other users (other steward projects on this machine,
 open files, active runs). `--apply` checks each location again (identity, disk, git, records, sealed data, runs,
 open files), asks for each in a terminal (the word `shared` for a folder another project uses), deletes through
 held descriptors without following links, records each deletion in `development/storage-cleanup.jsonl`, and reports
 the space freed per disk. `[storage.clean] paths` and `registry`; the machine registry of steward projects
 (`<config home>/projects.toml`, opt-out).
- **Milestones and `steward timeline`:** `development/milestones.toml` (due time with its time zone, kind, gate,
 tasks, items, needed signatures, buffer); soonest first, days left, progress from the records, ready / on track /
 at risk / late, and the recorded outcome. R-70 `milestones.valid` (advisory).
- **Supervised sprints:** `development/sprints/<id>.toml` and its hash-chained ledger; `steward sprint plan` (from
 the board, the exchange or a milestone), `check`, `start [--watch]`, `go [--retry]`, `hold`, `skip`, `stop [--now]`,
 `status`, `report`, `signatures`; claude-code, codex and shell adapters; each task through `steward run` in its
 own worktree and branch; tasks start on order by default; a task is done only when its `done` commands pass; the
 branches wait for the human's merge; sign-ahead or sign-later advice for the signatures tasks need. R-71
 `sprint.valid` and R-72 `sprint.closed` (advisory).
- Guides: "Clean up a project's storage", "Plan to a deadline", "Run a supervised sprint"; the `using-steward`
 skill points to cleanup and to approvals while the human is away.

### Fixed (the known issues of 0.12.0)
- **U5:** exchange rollback never replaces an entry that appeared meanwhile; a failed write removes only its own file;
 an item whose receipt reached the ledger is kept.
- **U6:** chained hook removal restores the original in one rename; a foreign hook replaced with `--force` is never
 recorded as steward's; manifest records are typed; a chained link is bound by its target.
- **U7:** `announce` reads the changelog at the tag, ignores IDs in code blocks and lists only this release's items; a
 consumer records shipment only of items it sent to that sender, and a retry completes them.
- **U9:** `pull` imports an original only after the response and the whole original validate and the peer's ledger
 records receiving it.
- **U14:** every occurrence of a term is counted against its allowances; the handoff applies them as R-07 does.
- **U15:** `release manifest --output` never overwrites a recorded file or writes through a link; locks in `--dist`
 are read only inside it.
- **S9, S10, R4, R18:** remedies of helper-built codes; the core quick start from the installed wheel; owner locks
 released through a move-aside check; a bundle entry bound only with its record hash.

### Known issues in 0.13.0
All are required tasks of the next release.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| V5 | Medium | concurrent registrations can overwrite each other in the machine registry; `init` does not register; peers and nested links are not consulted for shared use | run `steward check` once in each project |
| V7 | Medium | a partially failed recursive deletion is not recorded; plan and ledger folders are not checked for links | check the folder after an error |
| V9 | Medium | the timeline evaluates gates without `--final` and reads the exchange ledger without checking it | run `steward check --final --gate submission` before a submission |
| V14 | Medium | `sprint start --watch` returns before a future window opens, and can poll quickly while a held task waits | start it inside the window |
| V15 | Medium | R-71 and R-72 do not bind the ledger to the sprint's plan or check its transitions; R-72 accepts an older report | regenerate the report after the sprint |
| (notes) | — | partially verified 0.12.0 fixes: U5 (announce and import roll back without the receipt check), U6 (a 0.12 chain with a linked original), U7 (retry order; mismatched fence markers), U9 (legacy receipts accept any state), U14 (`session close --end` handoff scope), U15 (other recorded files and repository locks), S9 (the generated reference lacks per-code remedies), R4 (session cache removal by name) | see the review |
| R3 | Low | `session close --end` takes a process with the lock file open as its holder | stop toolkit processes yourself when in doubt |
| R7 | Low | an inbox item received before 0.9.0 has no receipt hash and cannot gain one | R-54 lists them as unverified |

### Upgrade notes (from 0.12.0)
- None required. Storage cleanup, milestones and sprints are opt-in. `steward check` now adds this checkout to the
 machine registry; turn it off with `[storage.clean] registry = false` or `STEWARD_NO_REGISTRY=1`.
- The default gate is unchanged (61 rules); R-70 – R-72 are advisory.
- `exchange announce` reads the changelog as committed at the tag: commit the release section before tagging.

## 0.12.0 (2026-11-24): every known issue fixed, the adopters' requests, signing later
Pre-release, not on PyPI. Per development/design/RELEASE_v0.12.0_SPEC.md, on Muiz's decisions of 2026-11-24 ("lets
fix all the known issues, any requests/feeback from any of the consumers and then aim for 0.12 release today"; "yes
to all three, go ahead"). Review: development/assessment/2026-11-24-review-v0.12.0-1eb02cd.md (U1 – U17; the six high
findings and U8, U10, U12, U16, U17 fixed in one pass).

### Known issues in 0.12.0
All are required tasks of 0.13.0.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| U5 | Medium | exchange rollback restores a foreign entry by rename, which can replace one that appeared meanwhile; a ledger sync failure after a complete append can leave a receipt without its item | rare (needs a concurrent writer or a disk error); check `steward exchange status` after an error |
| U6 | Medium | a failed forced hook replacement, or a failed restore rename during removal, can leave a user hook removed or inactive; malformed manifest fields inside an object pass | if `hooks install --force` or `hooks remove` reports an error, check `.git/hooks` by hand |
| U7 | Medium | `announce` reads the working-tree changelog, counts IDs inside fenced code, and the consumer records shipment by item name alone; a retry after receipt skips missing observations | commit the changelog before announcing; keep item IDs out of code blocks in delivered sections |
| U9 | Medium | `pull` imports an original by the peer's own claims, before the response is validated | review an imported original before relying on it |
| U14 | Low | allowed occurrences after a refused one on the same line are not counted; the handoff check ignores occurrence allowances | — |
| U15 | Medium | `release manifest --output` follows a linked ancestor and can overwrite an input artifact; R-42 reads `--dist` locks without the same checks | write the manifest to a plain folder outside the artifacts |
| (notes) | — | partially verified: S9 (remedies of helper-built codes), S10 (no from-install walkthrough), R3 (an open file is taken as the lock holder), R4 (cache path reopened before removal; lock release by name), R7 (two state reads; an item with state but no receipt), R18 (`record_bound: true` with a null hash) | see the review |

U1 (design): while a policy change waits for its signature, R-33 is INCOMPLETE and the pre-commit hook (which blocks only
on FAIL) lets commits through; every gate that requires R-33 stays NOT ELIGIBLE. This is the approved behaviour of
signing later; the queue entry must now be this repository's, against the trusted baseline.

### Fixed (the known issues of 0.11.0 and 0.10.0)
- **T8:** a bare home directory (`/Users/name`, `C:\Users\name`) is a local path, in pages and everywhere else.
- **T9:** `[docs] dir` and `generated` are plain relative folder names, and `generated` is a folder inside `dir`;
 anything MkDocs cannot build is a configuration error.
- **T14:** an exchange page cites the item files too (pattern, count and one digest), so a body-only edit makes it stale.
- **S4:** `hooks install` is one recorded transaction (the manifest first, then the hooks, then the manifest again);
 a failure part way leaves every hook recorded and removable. An unreadable manifest is refused, never treated as
 empty. A stock 0.9.0 chained hook is adopted by `hooks install --chain`.
- **S5:** R-53 fails an exchange item that is not UTF-8 anywhere in the file, the body included.
- **S6:** the scrub check reports a failed or empty inventory and unreadable files, and finds adopter codes.
- **S7:** creating an exchange item leaves nothing behind when it fails.
- **S8:** the reference generator writes through a held directory and refuses links.
- **S9:** `steward explain` and the reference list codes built at run time, and give each code's own fix where the
 source has one.
- **S10:** each quick start states its expected gate, and the test runs it to that gate; the install line pins the
 version the pages describe.
- **The partially verified 0.9.0 notes:** R1 (an overlay never reshapes an invalid base gate), R3 (a process is stopped
 only when it holds its own ownership lock and its command line names steward; a failed stop is reported), R4 (bundle
 sidecars never through links; staged worktrees carry their owner), R5 (a chained original is restored only while it
 is the file that was chained; unrecorded hooks count only when byte-exact), R6 (rollback moves the entry aside
 first), R7 (an inbox file without a state gets its receipt), R10 (R-54 judges from one verified read), R12 (R-58
 tells absent from unreadable; only an Unreleased heading starts its section), R14 (R-63 tells an unborn repository
 from an unreadable HEAD), R17 (every power row is validated), R18 (RepoTags; legacy bundle entries), R20 (a job's
 group is signalled even when its tree cannot be listed; a supervision error still records an outcome).

### Fixed and added (requests and defects from the adopters)
- **:** `exchange announce` ships each received item the changelog names as delivered (it refuses
 undecided ones); the notice lists each consumer's shipped items and the consumer records them; R-53 reports an item
 deferred to a version a later release has passed (`R-53.deferred_stale`).
- **:** R-59 applies both the last tag and `[branches] since`.
- **:** R-57 reads a next ID before a full stop, and a status followed by a qualifier.
- **:** `session close` skips steward's ledger lock files.
- **:** the handoff is scanned with each term list's scope, as R-07 scans that path.
- **:** `[branches] release_tag_on = "merged-parent"`, in R-59 and pre-push.
- **:** a re-filed item may alias the merged item that names it.
- **:** `exchange pull` imports this project's own items that exist only in the peer's inbox.
- **:** `steward run` holds signals from before the run is recorded, so a signal during setup still
 records an interrupted outcome and exits 128 + N; an interrupted run never records exit code 0.
- **:** pre-push verifies `steward/auth/*` and anchor tags as signed records instead of gating their commit.
- **:** the `steward.toml` template shows `[[terms]]` (with `allow_occurrence`) and `[exchange]`.
- **:** a received item's `shipped` note must start with an existing release tag; `exchange init` writes
 the state tables, generated from the state machines.
- **:** a received response is noted (`acknowledged → noted`) with no decision clock; a response records the
 hash of the item it answers, and one that answers other bytes (an ID collision) is not recorded against the item.
- **:** `[[terms.allow_occurrence]]`: one accepted occurrence (path, term, context, count, file hash),
 narrower than a whole-file `allow`, in R-07 and the release audit.
- **:** `release manifest --output FILE`; a relative lock beside the artifacts is read from `--dist`.
- The R-33 fix hint names `--expires`.

### Fixed (the 0.12.0 review)
- **U1:** a queued approval counts only for this repository and the trusted baseline.
- **U2:** pre-push verifies a reserved tag by the object pushed, under its own name, against the pinned trust root.
- **U3:** `sign-pending` signs exactly the bytes it showed, reads the queue without links, and never signs another
 repository's payload.
- **U4:** exchange IDs (`responds_to`, shipped lists) are checked before any path is built from them.
- **U8, U10:** a malformed or foreign `## Answers` block is a mismatch; an alias needs a merge into the new ID, in
 this project's outbox.
- **U11:** the exchange documentation page never reads a linked or sealed record.
- **U12:** a signal after the job ended makes `steward run` exit 128 + N.
- **U13:** a job whose tree cannot be listed is still escalated to KILL; cleanup is incomplete when the process table
 cannot be read.
- **U16:** `mkdocs.yml` quotes the docs folder and the navigation paths.
- **U17:** a tracked record that looks like a lock file still counts in `session close`.
- R-67: a huge JSON integer in a power row is invalid, never an internal error.

### Added
- **Signing later:** `steward authorize pending` and `sign-pending` (with `--all-projects`); while the policy files
 are exactly a prepared `policy.change`, R-33 is INCOMPLETE `awaiting_signature`, not FAIL. Guide: "Sign ahead, or
 sign later".

### Upgrade notes (from 0.11.0)
- **Hooks installed by 0.9.0 with `--chain`:** run `steward hooks install --chain` once (it adopts the exact 0.9.0
 wrapper and records it); then `hooks remove` works as usual.
- **A chained hook's original** is now bound by hash: if you edit `pre-commit.local` after chaining, `hooks remove`
 leaves it in place and says so.
- **`[docs]`:** `generated` must be a folder inside `dir` with plain names (the defaults are).
- **Exchange:** `respond … shipped` needs a note starting with an existing tag (`v1.2.0: …`). Received responses can be
 moved to `noted`. To get the state tables, delete `exchange/README.md` and run `steward exchange init`.
- **Responses written by 0.12.0** carry a `## Answers` line in their body; older readers ignore it.
- **`session close`** ignores steward's lock files; a personal global git excludes file is not consulted (it can hide
 real records), so add project ignores to the repository's `.gitignore`.
- **R-42:** a release manifest written before 0.10.0 whose bundle entries have no record binding is reported as
 `R-42.bundle_record_stale`; run `steward release manifest` again.
- Upgrading from 0.10.0: follow the 0.11.0 upgrade notes as well.

## 0.11.0 (2026-11-24): a documentation site for each project
Pre-release, not on PyPI. Released on Muiz's decision after one fix pass of the review: "Go ahead and tag and push".
Per development/design/RELEASE_v0.11.0_SPEC.md. Review: development/assessment/2026-11-24-review-v0.11.0-4dd0531.md
(T1 – T14; the six high findings and T7, T10 – T13 fixed).

### Known issues in 0.11.0
All are required tasks of the next release, with the known issues of 0.10.0 below.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| T8 | Medium | the local-path check misses a bare home directory with no path after it (in pages and elsewhere) | review generated pages before publishing; keep home paths out of titles |
| T9 | Medium | `[docs] dir` and `generated` are checked only for escaping the repository; an equal, detached or YAML-significant setting gives a site MkDocs cannot build | keep the defaults, or a plain `generated` folder inside `dir` |
| T14 | Low | exchange pages cite the state ledger but not the item files, so a body-only edit does not make the page stale | — (bodies are never published) |

### Added
- **`steward docs init [--pages]` and `steward docs build`:** a MkDocs site for the adopting project, generated from
 its records (overview, benchmark contracts, runs, reported values, releases; decisions and exchange items opt-in,
 titles only). Each page names its records by path and hash; the same records give the same bytes; every page
 passes the term lists and the local-path check before anything is written. `--pages` adds a GitHub Pages workflow.
- **R-69 `docs.current`:** the generated pages exist, match the records, and hold nothing private.
- The guide page "Publish your project's documentation".

### Fixed (the 0.11.0 review)
- **T1:** a page whose source is gone is removed by `docs build` and reported by R-69.
- **T2:** an unusable term list refuses publication; it is never a clean scan.
- **T3:** the R-07 line waiver does not apply to the publication scan.
- **T4, T10:** the Pages workflow regenerates and compares the pages before a read-only build, and deploys from a
 separate job; the scaffold itself is scanned.
- **T5:** decision titles come only from dated entry headings outside code blocks.
- **T6:** sources are read only inside the project, never through links, and never when sealed.
- **T7, T12:** R-69 refuses a linked folder and compares bytes.
- **T11, T13:** an invalid run ledger or a generated contract is never published.

### Upgrade notes (from 0.10.0)
- None required. `steward docs` is opt-in: R-69 is NOT_APPLICABLE until `[docs]` is configured (`steward docs init`).
- Upgrading from 0.9.0: follow the 0.10.0 upgrade notes as well.

## 0.10.0 (2026-11-24): hardening and usability
Pre-release, not on PyPI. Released on Muiz's decision after one fix pass of the review, as for 0.9.0: "Go ahead and
tag and push". Per development/design/RELEASE_v0.10.0_SPEC.md. Review:
development/assessment/2026-11-24-review-v0.10.0-d04235b.md (S1 – S10; the three high findings fixed).

### Known issues in 0.10.0
All are required tasks of the next release. None is a known false pass of a configured rule except S5.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| S4 | Medium | hook installation changes the hooks before writing the manifest; a failed manifest write can leave a wrapper unrecorded | if `hooks install` reports an error, run `steward hooks remove`, then install again |
| S5 | Medium | R-53 reads exchange items with invalid bytes replaced, so a corrupt body under a valid header can pass | — (items are written by steward) |
| S6 | Medium | `tools/scrub_check.py` ignores a failed `git ls-files` and unreadable files | run it in a checkout whose index is readable |
| S7 | Medium | exchange creation can leave an item if tracking its directory fails after the write | remove the stray outbox item by hand |
| S8 | Medium | `tools/build_rule_reference.py` writes by pathname, through links | do not link `docs/reference` |
| S9 | Low | `explain` and the rule reference miss some interpolated result codes and give one fix per rule | — |
| S10 | Low | the quick-start test does not follow each quick start from install to an ELIGIBLE gate | — |
| R1, R3 – R7, R10, R12, R14, R17, R18, R20 | (notes) | the review rated these 0.9.0 fixes partially verified; its notes list remaining edge cases | see the review |

### Fixed (the 0.10.0 review)
- **S1:** run cleanup never raises or hides the outcome; process enumeration falls back to observed members, and an
 incomplete cleanup is recorded.
- **S2:** an unreadable trust pin is unavailable evidence (R-33 UNKNOWN, R-38 blocks, verification refuses), never a
 fall-back to the repository's own policy.
- **S3:** ownership locks are taken over only when regular, singly linked and this user's, and released or swept only
 while still the held inode.

### Fixed (the known issues of 0.9.0)
- **R3:** `session close --end` stops only a process that holds steward's ownership lock (`.steward/owners/`), with a
 matching identity and command line.
- **R4:** cache removal and bundle writes keep the checked directory descriptor through the change.
- **R5, Q7:** hooks are owned by a manifest of what steward wrote (`.steward-hooks.json`, by hash); every hook change
 goes through the checked hooks-directory descriptor.
- **R6:** exchange rollback works in the directory descriptor held since the item was created.
- **R20:** `steward run` marks its job with a token and signals only token-bearing or observed members of its group.
- **R1, R7, R10 – R12, R14, R16 – R18:** overlay rule ids and malformed gates; observations once, after an intact
 receipt; R-54 clocks from acknowledgement; redacted, budgeted session-end output; R-58, R-63 and R-66 git failures
 are UNKNOWN; the frozen writer needs a heading; whole upgrade transitions; R-67 table validation; image lists and
 per-archive tags; stale bundle records.
- **Found by fuzzing:** huge TOML integers, deeply nested JSON and non-UTF-8 exchange items no longer crash a rule.

### Added
- **`steward explain R-xx`:** what a rule checks, why, its result codes and fixes, and what a PASS does not mean.
- **A quiet summary:** not-applicable rules are folded onto one line that names each; `--summary --all` lists them.
- **The user guide** (`docs/`, MkDocs Material, `mkdocs.yml`): start page, quick starts, the worked example, guides
 for single- and multi-project governance, concepts, troubleshooting, and generated rule and command references
 (`tools/build_rule_reference.py`). Published on GitHub Pages when the repository is public.
- **Hardening:** the scenario suite (17 threats), seeded fuzzing of 23 parsed file types, property tests, performance
 budgets (`STEWARD_SLOW=1`), and the scrub check (`tools/scrub_check.py`).

### Upgrade notes (from 0.9.0)
- Installed hooks are recorded in `.git/hooks/.steward-hooks.json`; run `steward hooks install --force` once so an
 existing installation is recorded (a chained one: `steward hooks remove`, then `hooks install --chain`).
- `steward check --summary` folds not-applicable rules; scripts that counted those lines should use `--all`.

## 0.9.0 (2026-11-24): exchange step 2, release notices, session sign-off, the overlay, new checks
Pre-release, not on PyPI. Released on Muiz's decision after one fix pass of the re-verification: "Fix and move on to
0.10 after first fix pass.. but we need them to be fixed in 0.10". Per development/design/RELEASE_v0.9.0_SPEC.md.
Reviews: development/assessment/2026-11-23-review-v0.9.0-711db5d.md (Q1 – Q33, fixed) and
2026-11-24-reverification-f895128.md (R1 – R21; the false-pass and integrity ones fixed).

### Known issues in 0.9.0
All are required tasks of 0.10.0. Each is a gap in hardening, not a known false pass of a configured rule.

| ID | Severity | Issue | Until 0.10.0 |
|---|---|---|---|
| R3 | High | `session close --end` identifies steward's processes by pid, start time and command line, not by a recorded ownership token | run `--end` only in your own checkout; it never signals a process whose identity changed |
| R4 | High | session cleanup and bundle publication re-open checked folders by pathname | do not run them while another process rearranges the repository |
| R5 | High | a chained hook wrapper is recognised by its text | do not edit installed hooks by hand; `hooks remove` before changing them |
| R6 | High | exchange rollback keeps its identity map per path, with a short check-to-unlink interval | — (rollback happens only after a failed ledger write) |
| R20 | High | `steward run` has a short setup interval before its process group is watched, and the group identity is not re-verified | — |
| Q7 | (limit) | hook installation writes by pathname after checking each component | install hooks when nothing else is changing the repository |
| R1, R7, R10 – R12, R14, R16 – R18 | Medium | overlay edge cases, duplicate observations on retry, decision clocks after verification, session-close output, changelog and tag-read failures, frozen-record replacement order, power-table coverage, release-evidence normalisation | see the re-verification report |

### Fixed (the known issues of 0.8.1)
- **P1:** pre-push refuses a pushed tip without `steward.toml` when the invoking checkout's policy is pinned (an env
 trust root, a per-user pin for the checkout, or a pin for its repo_id), whatever `--unconfigured` says.
- **P2:** `steward ledger recover` runs every check of an append before its first write. It truncates through the
 checked descriptor and creates the quarantine file exclusively, in a directory reached without links.
- **P3:** ledger and lock opens never block (a FIFO is refused at once), and a multiply linked lock file is refused
 before it is locked.
- **P4:** hook installation checks every component of the hooks path for links, from the repository (or the
 filesystem root, for a path outside it) down.
- **P5:** a pushed tip whose paths collide on a case-insensitive or normalising volume is refused, on any volume; the
 `exchange/` link check ignores case; blob reads are bounded by bytes (64 MiB per read, 256 MiB per blob).
- **Spec §9 limit:** exchange writes and the exchange ledger walk from the repository by directory descriptor, so an
 ancestor replaced after the check cannot redirect a write.

### Fixed (requests received for 0.9.0)
- ** (high):** R-38 no longer passes when no base holds the decisions log: it checks the log's own history
 and the working tree (`R-38.append_only_history`).
- **:** template-format decision entries may wrap a field or nest a list under it.
- **:** a linked worktree's or submodule's `.git` file is never scanned.
- **:** R-07 checks local paths with term lists alone, as the release audit does.
- **:** `/home/` or `/Users/` inside a web URL is not a local path (a `file://` URL still is).
- ** (high):** a SIGINT, SIGTERM or SIGHUP to `steward run` now stops its job's process tree first,
 records the run as interrupted, releases the slot afterwards, and exits 128 + the signal.
- **:** pre-push refuses when its temporary worktree cannot be removed.
- ** – 027:** the requester's side of the exchange: pulled responses are observations of the receiver's
 state; outbox items may reach `shipped` or `adopted` from `filed`; a receiver's tag is stated, not looked up here.


- **Per-artifact release audit rules:** `[[release.artifact]]` with `match`, `forbid` and `require`,
 and `[release.checks]` with `expect` and `same_version`. New audit codes `forbidden_member`, `missing_member`,
 `missing_artifact` and `version_mismatch`, shared by `steward release audit` and R-42.
- **R-56 `boundary.imports`:** `[boundary]` packages, forbidden imports (AST: `import`, `from`, literal
 dynamic imports; a computed one is UNKNOWN) and forbidden distributions in `pyproject.toml` (dependencies, extras,
 dependency groups; `allow_groups` exempts e.g. `dev`).
- **R-57 `tasks.board`:** `[tasks]`: unique IDs across specs and archive, open specs on the board, a
 `Next unused ID:` above every ID in use, statuses from the task template.
- **R-58 `changelog.unreleased`, advisory:** files changed since the last release tag need a non-empty
 `Unreleased` section changed in the same range. The default gate does not require it; a named gate may.
- **R-59 `branches.model`:** `[branches]`: every first-parent commit of the release branch tagged,
 `--no-ff` merges into the integration branch since the last tag, branch names from `task_patterns`. Pre-push refuses
 an untagged tip of the release branch.
- **One canonical skills directory and R-60 `skills.copies`:** `init --skills A --skills B` writes one
 copy in A and a relative link at B (a `STEWARD_SKILLS` pointer file where links cannot be made), names A in the
 AGENTS block and in `[skills]`. R-60 reports drift, dangling links and missing copies.
- **Release bundles:** `steward release bundle NAME --paths … [--test-report CMD]` writes a
 byte-deterministic zip (sorted entries, fixed time, modes 0644 / 0755, fixed creator system and level) and a
 `NAME.bundle.json` record into `[release] bundles` (default `dist/bundles`). The manifest records every bundle;
 R-42 fails on `R-42.bundle_mismatch`.
- **Reproduction gate and R-52 `repro.current`:** contracts `steward.repro/0.1` (`[repro] contracts`),
 `steward repro manifest ID --from DIR` (reference hashes in the tool's canonical form: bytes, or sorted JSON without
 the volatile pointers), `steward repro check ID --work DIR` (exact, or per-pointer tolerances against the
 `reference` copies; one entry in `development/repro.jsonl`). R-52 needs a passing check on the current tree, with
 the current contract and manifest. The replay itself stays with `steward run`.
- **Exchange protocol, step 2:**
 - `steward exchange pull [PEER]`: items addressed here, read from each `[exchange] peers` repository's committed
 outbox (never its working tree; nothing written to it). An ineligible peer is refused with its reason and the
 one-way command. Each received item records the peer, its commit and the file's hash. A changed item is never
 replaced.
 - `steward exchange respond ID STATE --note …`: a response item and the state change, recorded together.
 - **R-54 `exchange.inbox`:** an inbox item edited after it was received fails; an acknowledged item without a
 decision after `[exchange] ack_days` is INCOMPLETE.
 - R-53 checks this project's outbox, one-way and response items against its public term lists.
- **Session sign-off and resumption (section G; DESIGN_session_handoff, approved S1 – S5):**
 - `steward session close --decisions-logged --next … [--question …] [--agreement …] [--read-first …]`: refuses
 with uncommitted process records (unless `--allow-dirty`), lists open findings and exchange items by ID, and
 writes one `HANDOFF.md` (`[session] handoff`) within `[session] budget_words` (default 600, at most 1 500) after
 the R-07 term lists and the local-path check. It copies no record and reads no transcript.
 - `--end` also stops the toolkit's own processes for this repository (unfinished `steward run` supervisors, the
 MCP server via its new `.steward/mcp.pid`), removes leftover staged pre-push worktrees and `.steward/cache/`, and
 prints `[session] end_hint`: Bio-STEWARD cannot end or delete the agent session or its transcript.
 - `steward session start` prints the constitution version and the handoff, nothing else.
 - **R-55 `session.handoff`, advisory:** present, its seven headings, within budget, no private text, committed,
 and not older than the last decisions-log commit.
- **R-61 `files.conflict_markers`, on by default:** unresolved merge-conflict markers FAIL (also at
 pre-commit); `steward: allow conflict-markers` exempts a file.
- **Several decisions logs:** `[integrity] decisions` takes a list or globs; R-38 checks each log.
- **Changelog entry fields:** `[changelog] entry_pattern` and `ready`; R-58 `entry_malformed`, and
 `not_ready` under `--final`.
- **Declared shipped secrets:** `[[release.shipped_secret]]` with a decision: reported
 (`R-42.shipped_secret`), not refused.
- **Attribution ledger and R-62 `agents.ledger`:** `steward agents attempt|score`; self-scores, scores
 of unknown attempts and overrides without a reason are refused and FAIL.
- **Dataset roles per consumer:** `consumers = { study = "role" }`, a `reserved` role, and
 `steward integrity access DATASET --consumer X --use develop|confirm|metadata` (allow or deny, with the reason).
- **Staged runs and R-68 `stages.records`:** `[[stages]]` (`reads`, `go`) and `[accrual]`;
 `steward stage run NAME -- CMD` refuses an outcome stage without its GO and the accrual stage below its minimum.
- **Run supervision:** `steward run --hang-cpu S` (no CPU progress, not log silence),
 `--socket-timeout S` (passed as `STEWARD_SOCKET_TIMEOUT`), and `steward shards plan` (longest-first balanced
 shards with a merge step).
- **Power planning and R-67 `benchmark.power`:** `steward benchmark power CONTRACT --effects FILE`
 (sign-flip or bootstrap, seeded) writes a power table; a contract's `minimum_units` below its `power_target` at a
 declared shrink is INCOMPLETE.
- **Frozen sets and R-63 `frozen.sets`:** `[[frozen]]` file sets (agent prompts, tool definitions,
 configuration, golden fixtures); `steward frozen record NAME` (a new version needs `--decision`).
- **Dependency upgrade parity and R-66 `dependencies.parity`:** a pin changed since the last release
 tag needs a complete `steward.upgrade/0.1` record; the procedure is the new core skill `dependency-upgrade`.
- **Container build contexts and R-64 `containers.context`:** per context and its `.dockerignore`,
 links leaving the context or into `dev_only` paths, secret-like files and large unignored folders FAIL.
- **Image bundles:** `steward release manifest --image TAG=DIGEST[@PLATFORM] --archives DIR`, and
 `steward release verify DIR` (changed, missing and extra archives and image tags).
- **Compose parity and R-65 `containers.compose`:** declared keys per service, user data on named
 volumes, shipped paths not dockerignored. Needs the new `[containers]` extra (PyYAML); UNKNOWN without it.
- **Skills `container-release` and `dependency-upgrade` (012):** the two procedures; the core bundle's
 description budget is 325 words (Muiz's decision).
- **Configuration overlay (B9), additions only:** `steward.local.toml`, or the file named by
 `STEWARD_CONFIG_OVERLAY`, may add gates, add rules to a gate (an overlay `default` gate keeps every default rule),
 raise `min_evaluated`, set `records_required = true` and add record globs. Any other key fails R-01
 (`R-01.overlay_refused`); never `[policy]`, trust settings or term lists. R-01 and R-33 report its hash.
- **Hook chaining:** `steward hooks install --chain` keeps an existing hook (also a symlink) as
 `NAME.local` and runs it before steward's; `steward hooks remove` restores it.
- **`[branches] protected`:** branch protection for the hooks without declaring `[release]`.
- **`[policy] state = "pending"` ** for a decided policy whose trust root is not set up yet.
- **docs/ci.md:** CI install from a private repository, a workflow, the approval key and the CI trust
 root.
- **Release notices:** item kind `release` (`CODE-REL-NNN`) with `version`, `tag`, `previous` and `breaking`;
 `[exchange] consumers` and `steward exchange announce vX.Y.Z` (one notice per consumer, with the CHANGELOG section;
 refused without its "Upgrade notes" or its tag; a consumer that is not a peer gets a one-way notice to export). The
 consumer acknowledges, then adopts (with a parity note) or declines. R-53 adds `R-53.upgrade_available`, never
 blocking, until then; `[exchange] uses` names the version a consumer uses.

### Upgrade notes (from 0.8.1)
- **Shipped secrets need a signed `waive` authorization** (constitution Article II.3): add
 `authorization = "steward/auth/<nonce>"` to each `[[release.shipped_secret]]`, with `[policy]` and a pinned trust
 root. Without it the member stays refused.
- R-61 is on by default: a committed conflict marker now FAILs the default gate.
- **Constitution 2:** read `steward constitution --changes`, then set `constitution = "2"` under `[steward]`. Until
 then R-51 reports `R-51.version_differs` (INCOMPLETE).
- `steward exchange new` skips IDs that a configured peer's committed ledger has recorded for this project's code.
- A pinned checkout now refuses to push a branch without `steward.toml`. Push such a branch from an unpinned checkout,
 or add a `steward.toml` to it.
- A blob over 256 MiB in a pushed tip refuses the push.
- Eight new rules (R-52, R-54 – R-60) and seven new areas; each is NOT_APPLICABLE until its table is added. A gate that lists
 rules explicitly is unchanged. The default gate requires R-52, R-54, R-56, R-57, R-59 and R-60 once configured, not R-55 or R-58.
- R-53 now fails when an item this project sends contains a term from a public term list.
- R-07 now checks local home paths when only `[[terms]]` lists are configured; set `[privacy] local_paths = false` to
 keep the 0.8.1 behaviour.
- R-38 may now FAIL where it passed: a rewritten decisions log is found even when no base holds the log.
- R-42 no longer fails on missing `LICENSE`, `README.md` or citation problems before a distribution is built;
 `steward check --final` and a built `dist/` still fail them.
- `steward run` stopped by a signal exits 130 / 143 / 129 and records `interrupted` (was: exited at once and left the
 job running).
- `steward exchange pull` also reads a peer's `responses/`; `steward exchange status` shows the receiver's last
 observed state.

## 0.8.1 (2026-11-23): adopter requests, one constitution, the exchange protocol
Pre-release, not on PyPI. Released on Muiz's decision with the known issues below, all planned for 0.9.0: "Push the
unresolved issues to the next release.. lets tag and release 0.8.1 after this".

### Known issues in 0.8.1
From the last re-verification (development/assessment/2026-11-23-reverification-a544ae3.md):

| ID | Severity | Issue | Until 0.9.0 |
|---|---|---|---|
| P1 | High | A pushed tip without `steward.toml` skips the pre-push gate, even from a pinned checkout | install the hooks with `steward hooks install --force --unconfigured refuse`; remote branch protection stays the enforcement point |
| P2 | High | `steward ledger recover` writes the quarantine file and the truncated ledger by pathname, before the link checks of an append | run it only on a ledger that is a regular file; check with `ls -l` first |
| P3 | Medium | A ledger replaced by a FIFO can block an append before it is refused; a hard-linked lock file shares its lock | keep `exchange/` and the ledgers as plain committed files; R-53 fails on links |
| P4 | Medium | Hook installation checks the hooks directory and its parent for links, not higher ancestors | install hooks only into a real directory; `--dry-run` shows the path |
| P5 | Medium | On a case-insensitive filesystem, two files in a pushed tip whose names differ only in case collapse into one when staged; large blobs are read whole | avoid case-only name differences; CI on a case-sensitive filesystem stays the check |
| (spec §9) | — | A directory replaced concurrently between the exchange guard's check and the open could redirect a write; this needs `openat`, and is a same-user concurrent-process limit | — |

Per development/design/RELEASE_v0.8.1_SPEC.md and DESIGN_exchange_protocol.md. It includes 0.8.0, which was
finalized but not tagged.
- **The constitution** (CONSTITUTION.md, version 1):
 - one governing document for the toolkit and every project that declares it (`constitution = "1"`);
 - `steward constitution [--version | --changes]`;
 - R-51 `governance.constitution`;
 - `init` declares it, and the agents block names it.
- **The exchange protocol, step 1:**
 - a fixed `exchange/` folder (outbox, inbox, responses, oneway) with a hash-chained state ledger;
 - the `steward.exchange/1` item format, with IDs `CODE-KIND-NNN`, never reused;
 - one state machine, and the default one-way protocol for projects without Bio-STEWARD;
 - `steward exchange init / new / state / receive / status / export`;
 - R-53 `exchange.items`.
- **Defects from adopters:**
 - git hooks work from linked worktrees, and gain `--dry-run` and `--protect`;
 - pre-commit blocks only on its gate's FAIL, and is quiet otherwise;
 - pre-push checks each pushed commit in a detached worktree, refuses deleting a protected branch, and skips
 unconfigured commits with a notice;
 - `init` names the main repository, takes `--project`, and writes templates by profile;
 - R-42 never passes with nothing built;
 - the gate line counts what it rests on, and `min_evaluated` sets a minimum;
 - the summary has a "Configured: N of M areas" line;
 - the `using-steward` rule catalogue is generated from the rules;
 - an invalid configuration blocks every gate.
- **Privacy:**
 - named `[[terms]]` lists, public or private, each with a scope, `allow` globs, case sensitivity and regex
 patterns;
 - `substr:` terms, and term labels as `list:line`;
 - the inline marker `steward: allow R-07`;
 - local home-path detection in R-07 and in the release audit;
 - binary assets excluded by default, and not-evaluated files counted by extension;
 - one audit function for R-42 and `steward release audit`.
- **Trust model:**
 - `authorize pin` stores the baseline commit, and `prepare` uses the trusted baseline;
 - R-33 reports a moving baseline, and FAILs when `[policy]` is removed while a trust root is pinned;
 - public term lists are part of the policy bundle;
 - `STEWARD_TRUST_SIGNERS` accepts the signer line, and the README has a CI recipe.
 - **Migration: re-run `steward authorize pin`** after upgrading.
- **Runs:**
 - shared slot directories (`[run] slots_dir`, `STEWARD_SLOTS_DIR`) and `--wait-timeout`;
 - the slot scope is recorded without a local path;
 - run records write the home directory as `~`.
- **Release:** `manifest --identity KEY=VALUE` with `[release] identities`, and `manifest --dist DIR`.
- **Records:**
 - `[paths] records` (the root of every default record path) and `records_required`;
 - the decisions-log entry format (opt-in) and the append-only check without a signing policy;
 - finding classes, the `no-blocking-no-wrong-result` stopping rule with known issues, and `accepted_on_tests`.
- **Templates and skills:**
 - the task template gains ID, branch, dependencies, owner, approver, work log and follow-ups, with the close-out
 rule;
 - new `HANDOFF.md` and `parity.md` templates;
 - patch-mode delegation and adoption companions;
 - README: installing before PyPI.
- **The pre-release review** (development/assessment/2026-11-23-review-v0.8.1-a615ec5.md) found N1 – N4 high,
 N5 – N10 and N12 medium, and N11 and N13 low. All were fixed before the tag, each with a regression test:
 - the pre-push hook no longer checks out the pushed tree (no checkout hook, no filter);
 - hook scripts hold no configured values in shell text;
 - a `repo_id` edit cannot detach the pin, and R-33 joins every gate while a trust root is pinned;
 - exchange writes never follow links out of the repository.
 - Pre-push checks each pushed ref's **tip**; intermediate commits are not checked.
### Upgrade notes (from 0.7.0)
1. Pin the new tag in your development requirements: `bio-steward @ git+…@v0.8.1`, or
 `uv tool install …@v0.8.1`.
2. **Re-pin the trust root:** run `steward authorize pin`. Old pins stored a branch name; 0.8.1 stores the commit
 and the checkout. Until you re-pin, R-33 reports `R-33.baseline_moving`.
3. **Reinstall the hooks:** `steward hooks install --force [--gate NAME]`. The scripts now only call steward. Remove
 any local pre-push adaptation first.
4. **Declare the constitution:** add `constitution = "1"` under `[steward]` (R-51 recommends it until you do), and
 read it with `steward constitution`.
5. **Term lists:** `[privacy] denylist_file` keeps working as the private list `denylist`. Reports now name terms as
 `list:line` instead of `#k`.
6. **Expect these new results:**
 - local home paths in committed files are now found (R-07 `local_path`). Rewrite them, or mark example lines with
 `steward: allow R-07`;
 - R-42 with nothing built is NOT_APPLICABLE (INCOMPLETE with `--final`).
7. **Templates:** `init` writes the contract and prior-work templates only for a confirmatory profile, or with
 `--templates`.
8. **Requests to the toolkit** now go to your own `exchange/outbox/` (`steward exchange init`, then `new`), with a
 one-line notice. Never write into another repository.

- **Deferred with notes to 0.9.0 (there is no 0.8.2):** SR-002, SR-008, AR-05, the AR-07 rule, AR-08, AR-09, AR-14, AR-15, exchange
 step 2, and the SR-006 overlay.

## 0.8.0 (2026-11-23, finalized, not tagged; released within 0.8.1): storage and an optional MCP server
Pre-release, not on PyPI. Per development/design/RELEASE_v0.8_SPEC.md.

The pre-release review (Codex, at 29ec92a) found one high issue (K1), six medium (K2–K7) and five low (K8–K12).
All are fixed before the release, each with a regression test written first, and are pending re-verification. The
review verified J1–J3, J5, J6, J8, J10 and J11 from 0.7.0.
- **K1 (high) and K3:** every git call goes through one helper (`fsutil.git_run`). It:
 - drops inherited `GIT_*` variables and system and user configuration (except for signing);
 - passes `--no-optional-locks`, so git never rewrites the index;
 - overrides the settings a repository could use to run a program (`core.fsmonitor`, `core.hooksPath`,
 `core.sshCommand`, `diff.external`, `credential.helper`, the pager);
 - forbids every transport (`protocol.allow=never`, `GIT_NO_LAZY_FETCH`), so a partial clone never fetches.
 - The MCP server no longer offers `authorize_list`: signature verification writes temporary files.
- **L1 (high), found by the re-verification of the K1 fix:**
 - `git status` could run a clean filter selected by the repository's `.gitattributes` and configuration. This was
 reproduced in a test;
 - no check runs `git status` any more. The report envelope records the commit, with `dirty: "not checked"` (the
 envelope is informational, never part of a verdict);
 - committed files are read with `git cat-file blob`, which applies no textconv or filters.
- **M1–M3** (re-verification of e7a6344, which verified K1 and L1; no high or critical finding remains):
 - over MCP, a refused signature verification is UNKNOWN (`*.verification_unavailable`), never a failed
 authorization;
 - a failed `git diff` is unknown review coverage, not coverage;
 - the protocol allow-list is empty (`GIT_ALLOW_PROTOCOL=""`), so no custom helper is permitted.
- **L2:** the MCP server never verifies signatures, because verification writes temporary files. Rules that need a
 signature report UNKNOWN there ("run `steward check` in a terminal").
- **L3:** no transport on any git version, whatever the repository configures: every protocol is denied by name
 (`protocol.<name>.allow=never`), and `GIT_ALLOW_PROTOCOL` names no real protocol.
- **K2:**
 - the artifact registry, DVC pointers and Git-listed files must resolve inside the repository;
 - MCP `runs` checks the ledger path, and returns only run IDs, labels, contracts, times, statuses and output
 hashes. It returns no commands or parameters.
- **K4:**
 - the DVC parser reads only `outs:` entries, without comments;
 - the pointer's hash is part of the verdict's inputs;
 - SHA-256, MD5 and size come from one read, and a file that changes while it is read is INCOMPLETE.
- **K5:** registry strings are TOML-escaped (newlines and control characters included), and the registry is written
 atomically after a read-back check.
- **K6:** MCP frames are limited to 1 MiB and must be UTF-8. An oversized, undecodable or too-deeply-nested frame
 gets an error reply, and the session continues.
- **K7:** R-43 counts module-level bindings inside `if` / `try` / `for` / `with` blocks, and treats a rebound
 `object` as unresolvable.
- **K8:** a dropped annex object is INCOMPLETE under `--final`, with its retrieval note.
- **K9:** a contract with no required split fails R-47 (`R-47.no_required_splits`).
- **K10:** read errors on split, metadata and results files name the file.
- **K11:** MCP checks argument types exactly. Request IDs must be strings or integers, arguments must be an object,
 an unknown rule is an error, and tolerances accept what the CLI accepts.
- **K12:** `steward storage audit` does not read the artifact registry.
- **R-50 `storage.artifacts`:**
 - large files kept out of git are registered (`development/artifacts.toml`, schema `steward.artifacts/0.1`) with
 SHA-256, size, a retrieval note and the tool;
 - a present file that differs is FAIL;
 - a DVC pointer (`PATH.dvc`) whose MD5 differs is FAIL;
 - a git-annex symlink's key is read without the content, and a key that differs is FAIL;
 - an absent artifact is named with its retrieval note, and is INCOMPLETE only with `--final`;
 - an entry without a retrieval note is INCOMPLETE;
 - a git-tracked file above `[storage] large_mb` that is not registered is INCOMPLETE;
 - artifacts are hashed by streaming, never held in memory.
- **`steward storage record PATH --retrieval TEXT [--tool dvc|datalad|manual]`**, **`verify`** and **`audit`**. The
 audit is read-only: it reports directory sizes against `[storage.caps]` and the largest untracked files. It never
 deletes, and no rule gates on it.
- **`steward mcp`:** an optional MCP server over stdio.
 - standard library only;
 - it implements the JSON-RPC subset: `initialize`, `notifications/initialized`, `ping`, `tools/list` and
 `tools/call`;
 - it has twelve read-only tools, each running the CLI's own command, so its results equal the CLI's;
 - no tool signs, prepares, approves, freezes, seals, unseals, waives, spends, runs a command or writes a file, and a
 test enumerates the surface;
 - path arguments must resolve inside the repository.
- **Skills:** `using-steward` names the later rules, `storage` and `mcp`. `change-impact` mentions R-50.

## 0.7.0 (2026-11-23): benchmark checks
Pre-release, not on PyPI. An independent pre-release review (Codex, at c2019ad) found no high or critical issue.
Its eleven findings (J1–J11) are fixed below, and I2 and I1 are fixed again through J1 and J7. These fixes are
pending the next re-verification; I3 is verified.
Per development/design/RELEASE_v0.7_SPEC.md. Reports say a benchmark is *checked for declared-rule violations*,
never that it is fair or leakage-free.
- **R-45 `benchmark.splits`:**
 - sample IDs repeated within a split or shared across splits;
 - with `[splits] metadata` (a CSV, one row per sample), groups shared across splits;
 - with `temporal = true`, train after dev / validation, or either after test;
 - unparseable times, and samples absent from the metadata, are INCOMPLETE.
- **R-46 `benchmark.datasets`:** a dataset whose `source` is a repository file must match its `sha256`.
- **R-47 `benchmark.results`:**
 - a results matrix `{split: {method: {metric: number}}}`, complete for every metric, method (the baselines and
 `candidate`) and required split;
 - values read exactly;
 - thresholds evaluated exactly and reported, never gating.
- **R-48 `benchmark.comparison`:** `[comparison] output` must come from a finished run whose recorded inputs include
 every split file with its current hash. For a confirmatory contract, the seed and resamples must be recorded.
- **R-49 `benchmark.leakage`:**
 - each of the seven undetectable leakage types is declared, as `checked` with evidence, or `not_applicable` with a
 reason;
 - undeclared types are UNKNOWN for confirmatory contracts (or with `[benchmark] require_leakage = true`), and
 advisory otherwise;
 - an unknown type key fails.
- **Commands:**
 - `steward check benchmark`;
 - `steward benchmark splits CONTRACT` and `steward benchmark results CONTRACT`.
- **Fixes for the pre-release review** (development/assessment/2026-11-23-review-v0.7-c2019ad.md: no high finding;
 J1–J11 fixed before release, each with a regression test written first; pending re-verification):
 - **J1:** split files and metadata are read once, through the check's snapshot, for the decision and the digest;
 - **J2:** metadata with duplicate columns, duplicate sample rows or short rows is FAIL (`R-45.metadata_invalid`).
 A blank group cell is INCOMPLETE (`R-45.blank_group`);
 - **J3:**
 - times are exact (numbers as decimals; dates as aware date-times), and NaN or infinite values are unparsed;
 - `temporal = true` without a `time_key` is INCOMPLETE;
 - digits-only times are numbers. Write dates as `YYYY-MM-DD`;
 - **J4:**
 - `[results] splits` cannot be empty;
 - a baseline may not be named `candidate`;
 - repeated JSON keys in a results file are refused;
 - **J5:** non-finite cells fail, and TOML `nan` is a failure, not an internal error. Thresholds use the literal
 written in the contract, and an unevaluable threshold is reported without changing the verdict;
 - **J6:**
 - `steward run` records each declared output's state before the command (`outputs_before`), and R-48 credits only
 a run that wrote the output (absent before, or bytes or modification time changed);
 - a run labelled for another contract does not count;
 - the best qualifying run decides;
 - a missing split file is INCOMPLETE;
 - **J7:** R-43 refuses a base class bound more than once in the module;
 - **J8:** leakage sentinels belong to R-49, so an advisory `unknown` no longer blocks through R-02;
 - **J9:**
 - missing and unreadable split files are named;
 - `steward benchmark splits` reports time ranges;
 - `steward benchmark results` shows the cell values and exits 65 on a malformed file;
 - **J10:** every benchmark path (split files, metadata, dataset sources, results, comparison output, leakage evidence)
 must resolve inside the repository;
 - **J11:** the freezing companion binds every split file and the metadata, and its preparation example includes
 `--expires`.
- **Contract additions:** additive and optional (`steward.contract/0.1` stays valid). The template documents them.
- **The `benchmark-contract` skill:**
 - it covers the new fields;
 - its leakage walk-through and its freezing steps move to companion files (`leakage.md`, `freezing.md`), loaded
 only when needed;
 - the skill body stays within its word cap.
- **The worked example:**
 - declares its sample metadata (donor overlap is now checked) and its leakage table;
 - it has no trained model, so it declares no results. Results and comparison provenance are shown in the tests,
 not in invented example numbers.

## 0.6.3 (2026-11-23): fixes for the 0.6.2 known issues
Pre-release, not on PyPI. Fixes H1–H7 (the 0.6.2 known issues) and I1–I3 (found by the re-verification of the H
fixes, which found no high or critical issue). H3, H4, H5 and H7 are verified by Codex. H1, H2, H6 and I1–I3 were
fixed after that review, each with a regression test, and are pending the next re-verification.
Each fix has a regression test written first and seen failing.
- **H1:** R-43 refuses a test in a `Test*` class with `__init__` or `__new__` (pytest does not collect it); nested
 `Test*` classes are accepted.
- **H2:** R-40 reads each claim source once per check and decides every claim, direct or through the registry,
 from that one snapshot.
- **H3:** a derived registry value needs provenance for every source behind it: a listed run must have recorded
 each one with its current hash (`R-40.not_from_runs` otherwise).
- **H4:** an out-of-range number is never evidence, even when two tokens are identical; a difference beyond the
 decimal range is `out of range`, not an internal error; out-of-range TOML registry values, claim values and claim
 tolerances report `R-40.out_of_range`.
 - **Verdict precedence (documented):** a difference found makes `diff run` *not repeatable* (exit 1), even when other
 values are not comparable or out of range. *Incomplete* (exit 2) is reported only when no difference is found.
- **H5:** display-lock digests must be SHA-256 (64 lowercase hex characters); others are
 `R-11.lock_entry_invalid` and earn no coverage.
- **H6:** an infinite claim tolerance is `R-40.invalid_tolerance`; NaN fails claim-map validation.
- **H7:** runs with no recorded metrics show precision `none`, not `binary64`.

**Fixes for the re-verification of b4190ac** (development/assessment/2026-11-23-reverification-b4190ac.md: H3, H4,
H5 and H7 verified; no high finding), each with a regression test written first. These were fixed after that
review and are pending the next re-verification:
- **I1:** R-43 finds constructors inherited from base classes in the same file. A base class imported from
 another module cannot be inspected, so a reference through it is refused (a possible false refusal, never a false
 pass).
- **I2:** one snapshot per check. `Ctx.read` reads each file once, and every rule (R-10, R-40 and the others) and the
 verdict's input digest use those bytes.
- **I3:** every negative or non-finite claim tolerance (`-inf`, `inf`, `nan`, `-1`) is `R-40.invalid_tolerance`. The
 claims schema no longer states a minimum; the rule enforces it.

## 0.6.2 (2026-11-23): release review gate, runtime fingerprints, git hooks, red-team rounds 2 – 6
Pre-release, not on PyPI. Six rounds of independent red-team review (Codex) since 0.6.1; every high and critical
finding is verified fixed. The last review (development/assessment/2026-11-23-reverification-7a67d8b.md) found the
known issues below. The release was made with them on Muiz's decision: "i want you to move on to the release now, with known issues for future release if codex has any identified".

### Known issues in 0.6.2
To be fixed in 0.6.3, each with a regression test written first. None is high or critical.

| ID | Severity | Issue | Until fixed |
|---|---|---|---|
| H1 | Medium | R-43 accepts a plain test reference pytest cannot collect (a `Test*` class with `__init__`) | name only tests in classes without a constructor, or confirm with `pytest --collect-only` |
| H2 | Medium | R-40 can pass two claims that rely on different revisions of one source file, if the file is saved during the check | do not write claim sources while `steward check` runs |
| H3 | Medium | R-40 does not check that the runs recorded the source files behind a *derived* registry value | claim the underlying values, or check their sources by direct pointers |
| H4 | Low | out-of-range numbers: two identical unrepresentable tokens compare equal; `±9e{MAX_EMAX}` with a tolerance raises; a mixed diff exits 1, not 2; extreme TOML registry or claim values raise | keep metrics within ordinary floating-point range |
| H5 | Low | R-11 credits integrity for lock digests that are not SHA-256 strings | regenerate locks with `steward paper displays --record` |
| H6 | Low | a claim `tolerance = inf` is reported as a value mismatch, not an invalid tolerance | use finite tolerances |
| H7 | Low | `diff run` labels runs with no recorded metrics as legacy `binary64` | read the label as "no exact metrics" |

**Fixes for the re-verification of 3e8cd37** (development/assessment/2026-11-23-reverification-3e8cd37.md), each
with a regression test written first and seen failing. Three are design narrowings, so each class cannot recur:
- **G2 (narrowed):** R-43 accepts only plain test references (`path::test_x`, `path::TestC::test_x`); a `[parameter]`
 suffix is refused. pytest's ID escaping is no longer reproduced. The E5 and D8 regression tests now expect
 parameter references to be refused.
- **G3 (narrowed):** a number whose exponent is beyond the decimal limits, or whose exact difference would need more
 than 10^6 digits, is `out of range`: `diff run` reports it as such (incomplete, exit 2), and R-40 reports
 `R-40.out_of_range` (UNKNOWN). Exact inequality with no tolerance still needs no arithmetic.
- **G7 (narrowed):** R-40 reads the claim map once, and each claim source once. Validation, exact numbers, the value
 and every evidence hash come from the same bytes.
- **G1:** claims through paper registry pointers read the source exactly (JSON, TOML, CSV cells); a derived value is
 labelled `R-40.derived_binary64`.
- **G4:** a lock entry without recorded fingerprints is `R-11.lock_entry_invalid` (FAIL) and earns no coverage; a
 malformed lock no longer raises.
- **G5:** `--tol` requires `POINTER=SPEC`; `=SPEC` names the root.
- **G6:** claim tolerances are validated as written (a tiny negative is refused even for equal values); messages show
 the exact numbers compared, in plain notation.
- **G8:** the text output of `diff run` names each run's metrics precision.

**Fixes for the re-verification of 328a17f** (development/assessment/2026-11-23-reverification-328a17f.md), each
with a regression test written first and seen failing:
- **F1:** a run keeps its metrics file's text (`metrics_text`), and fractional numbers are read as the exact decimals
 written, in `diff run` and in R-40 claim sources and claim values. Records written before this keep binary-float
 values; `diff run` reports `metrics_precision` (`exact` or `binary64`) for each run.
- **F2:** R-11 earns integrity coverage only when a display fingerprint was compared with the lock
 (`R-11.fingerprints_compared`); a missing lock earns none, a stale lock (compared, failing) keeps it.
- **F3:** R-43 refuses explicit parameter IDs that pytest would escape (non-ASCII or non-printable); reference the
 test without `[...]`.
- **F4:** `--tol POINTER=SPEC` splits at the last `=`, so a pointer may contain `=`.

**Fixes for the re-verification of 9bc2d9b** (development/assessment/2026-11-23-reverification-9bc2d9b.md), each
with a regression test written first and seen failing:
- **E1:** the relative-tolerance scale is taken context-free, so the caller's Decimal precision cannot round it.
- **E2:** extreme finite tolerances (up to the Decimal exponent limits) are decided by order of magnitude, never
 by materialising an out-of-range product; no internal error.
- **E3:** integer claim values and tolerances stay integers through validation (`steward.claims/0.1` schema
 regenerated), so R-40 compares them exactly.
- **E4:** an empty display manifest reports `R-11.nothing_to_check` and earns no integrity coverage.
- **E5:** R-43 accepts a test reference only if pytest would collect it with default naming: `test*` functions,
 `Test*` classes, and a parameter ID computed from literal `parametrize` arguments (`ids=`, `pytest.param(id=)`).
 IDs that depend on runtime values are refused; reference the test without `[...]`.
- **E6:** `--tol '=abs:X'` names the JSON root (`""`); `/` stays the property with an empty key.

**Fixes for the re-verification of 90d0622** (development/assessment/2026-11-23-reverification-90d0622.md). Each
has a regression test written first and seen failing:
- **D7 (high) / B3:** single use is decided when the authorization is consumed, under the ledger lock. Concurrent
 uses of one approval run the protected operation once.
- **B4:** git runs for verification and review drop every inherited `GIT_*` variable (`GIT_DIR`, `GIT_WORK_TREE`,
 `GIT_OBJECT_DIRECTORY`, `GIT_CONFIG_*`) and ignore user configuration, except when signing.
- **D1 / B1:** flattened metrics give each JSON node exactly one pointer (RFC 6901, `""` is the root); structure is
 typed, so no key such as `p#type` can impersonate it.
- **D2 / A1:** a positive repeatability verdict needs at least one compared metric value or output hash; structure
 alone is incomplete.
- **D3:** tolerances keep the decimal the user wrote (`abs:1e400` accepted); the boundary is decided without
 rounding; floats compare as the decimal they were written as. R-40 claim values use the same comparison.
- **D4 / B5:** R-42 fails when CITATION.cff or the claim map changed since the manifest, requires the configured
 claim map, and checks it with or without distributions.
- **D5:** a present PDF reader that cannot read the file reports `R-28.pdf_unreadable`.
- **D6 / A6 / B7:** coverage credits R-42 only when distributions were audited, and R-27 only when it traced
 something.
- **D8:** R-43 needs a named implementer (independence is shown, not assumed), a test that exists in the named file
 (parsed, not run), and a recorded re-verifier.

**Fixes for the v0.6.1 re-verification** (development/assessment/2026-11-23-reverification-v0.6.1.md). Each has a
regression test written first:
- **B4 / C1:** steward verifies the tag's SSH signature itself. It reads the tag object as raw bytes (replacement
 objects disabled) and runs the pinned `ssh-keygen -Y find-principals / verify`; only SSH signatures are accepted.
 `git verify-tag` and git's configuration are no longer involved.
 - *Note:* two concrete attacks (a forged PGP block judged by a repository `gpg.program`; hostile repository gpg
 settings) were already refused at v0.6.1. This is hardening.
- **B3 / A3:**
 - revocations and consumed nonces are the union of the pinned copy, the baseline's own `[policy]` paths and the
 working-tree paths, each read at the baseline and in the working tree;
 - a broken authorization ledger refuses rather than reading as empty;
 - spend, amend, unseal, confirmatory freeze and waivers require a pinned trust root (R-34 and R-38 report UNKNOWN
 for unpinned).
 - *Demonstrated before the fix:* repointing `revoked` or `ledger` in `steward.toml` re-enabled an approval.
- **B2 / A2:** an `unknown-price` budget needs a finite `calls=N`, and is refused before any reservation.
- **B1 / A1:** comparison keeps arrays, objects and empty containers; distinguishes missing metrics from falsey
 values; compares in exact decimal arithmetic (no overflow on huge integers); a key on one side only is a difference.
- **B5:**
 - R-42 fails when the claim map (R-40) does not pass;
 - the manifest records the claim map's hash;
 - `cffconvert --validate` runs when installed.
- **B6 / A5:** a missing PDF reader is reported as such (`R-28.pdf_reader_missing`, with an install hint), not as a
 missing PDF. The README states the PDF-reader prerequisite.
- **B7 / A6:** the coverage statement names the integrity rules that ran. R-28's reason says when fonts and bounds
 were not assessed.

**Runtime fingerprint and hooks:**
- **R-44 `release.fingerprint`** (`[release] fingerprint = ["src/pkg/**/*.py"]`):
 - an AST fingerprint per module (comments, whitespace and docstrings ignored);
 - `steward release fingerprint --record` writes the baseline;
 - a code change fails until reviewed and acknowledged with `steward release ack MODULE --reason TEXT` (an
 append-only ledger; one acknowledgement covers one fingerprint).
- **`steward hooks install [--force]`:**
 - pre-commit blocks on FAIL;
 - pre-push refuses force-pushes to `[release] protected` branches, and pushes when the gate is not eligible;
 - existing hooks are kept unless `--force`.

 Hooks can be skipped with `--no-verify`; CI with branch protection is the enforcement point.

**Release review gate:**
- **R-43 `release.review`:** an independent red-team review gate for releases.
 - It needs a review of the release commit (later changes that touch only documentation are still covered), a
 reviewer different from the implementer, and every high or critical finding verified with a regression test or
 accepted with a signed `waive` (`scope finding=ID`).
 - **Optional** (`[release] review_required = false` by default). When off, every report carries a "Recommended:"
 line before a public release.
- **Findings register** `development/assessment/findings.toml` (schema `steward.findings/0.1`).
- **New core skill `red-team-review`:** roles (reviewer, implementer, owner), the brief, the register, the
 re-verification.
- The name is fixed: **Bio-STEWARD**, Scientific Toolkit for Engineering, Workflow Assurance, Reproducibility, and
 Development.

## 0.6.1 (2026-11-23): first red-team fixes, release integrity
**Security and correctness fixes** (development/assessment/; each has a regression test):
- **C1:** signature verification is pinned to the system `ssh-keygen`. A repository's `gpg.ssh.program` can no longer
 fake a valid signature.
- **A3:** a pinned trust root:
 - sources: `STEWARD_TRUST_BASELINE` / `STEWARD_TRUST_SIGNERS` (CI), or `steward authorize pin` (a per-user
 `trust.toml` with signer keys by value);
 - an unpinned trust root makes R-33 UNKNOWN, never PASS;
 - R-33 reports the trust source, the baseline commit and the signer fingerprints;
 - `steward authorize anchor integrity`.
- **A1:** `steward diff run` needs two finished runs. Missing or non-comparable evidence is INCOMPLETE (exit 2);
 types are preserved (`true` ≠ `1`); NaN and inf are refused; tolerances must be finite and non-negative.
- **A2:** the spend guard decides and reserves inside one ledger lock (`Ledger.transaction`), so concurrent workers
 cannot share the last allocation. A spend authorization must name `models=` (and optionally `task=`), and calls
 outside its scope are refused.
- **A5, C2:**
 - files the example and the tests need are re-included despite global `*.pdf` / `*.lock` ignores;
 - `tools/example_setup.sh` regenerates the example;
 - `tools/ci_local.sh` tests a clean `git archive` export;
 - a test fails when a needed file is git-ignored.
- **A6:** reports show which kits were checked and which are not configured, plus a next action for every blocking
 result.
- **A4:** an explicit source-archive boundary (no `development/`), plus `CITATION.cff`.

**Release integrity (v0.6.1 slice):**
- `steward release manifest` (artifacts, locks, citation, claim-map status);
- `steward release audit` (every member of every wheel and sdist; development files, secrets and private terms
 refused);
- R-42 `release.integrity`;
- CI builds, audits and installs the wheel in a clean environment.

## 0.6.0 (unreleased; pre-release `0.6.0.dev0`): evidence
- **`steward run --metrics FILE`:** small JSON metrics are recorded by value. Run records now hash every repository
 file named in the command (`code`).
- **`steward diff run A B [--tol POINTER=abs:X|rel:X] [--default-tol …]`:** repeatability within declared tolerances.
 Environment, code, input and parameter differences are listed; the result never says "reproducible".
- **`steward diff impact`:** result files are classed stale, changed or current from their run records, with
 downstream paper values and displays, and a coverage line.
- **R-40 `evidence.claims`:** a claim map (`development/claims.toml`) ties each headline number to the runs that
 produced it. It fails claims with no run, from failed runs, whose source was rewritten after the run, or whose
 number differs.
- **R-41 `prior_work.links`:** claimed differences must cite existing contracts.

## 0.5.0 (unreleased; pre-release `0.5.0.dev0`): research integrity
- **`steward freeze NAME`:** snapshots protocol files, cohort ID lists (as hashed sets) and confirmatory parameters.
 Confirmatory contracts need a signed, single-use `freeze.confirmatory` and a decision reference; `--dry-run`
 prints the hash to approve.
- **`steward amend propose | apply`:** anyone proposes, recording the diff and the reason. Only a signed, single-use
 `amend` naming the proposal hash applies it, and it is refused if files changed after the proposal.
- **`steward seal | unseal DATASET`:** datasets are declared in `development/datasets.toml` with roles
 `development`, `sealed`, `spent`, `census-only`. `steward run` refuses sealed inputs with exit 77, matched by path or
 by content hash (copies under other names). An unseal needs a signed `unseal`, and the role becomes `spent`.
- **`steward integrity status`;** `steward run --contract ID`.
- **Rules:**

 | Rule | Checks |
 |---|---|
 | R-35 `integrity.frozen` | Drift, cohort changes as counts only, parameters, pending proposals |
 | R-36 `integrity.datasets` | Roles vs the record; sealed contents unchanged |
 | R-37 `integrity.sealed_use` | Run inputs and paper values reading sealed data |
 | R-38 `integrity.decisions` | Authorizations and decision references; DECISIONS.md append-only against the baseline |
 | R-39 `integrity.contract_frozen` | A confirmatory contract is frozen before its first run |

## 0.4.3 (unreleased; pre-release `0.4.3.dev0`): PresentationKit slices
- **Source adapters:** rules R-24 – R-29 now apply to Beamer, Quarto / reveal.js, PPTX and Keynote (through its
 exported PDF).
- **PDF layout checks:** minimum font size (normalised to a 960 pt wide slide; `typography.min_font_pt`) and text
 outside the slide.
- **`steward talk values NAME --write`** (Quarto `_variables.yml`); **`steward talk export NAME`** (Keynote → PDF,
 macOS).
- **PPTX:** explicit font sizes, off-slide shapes, notes, and pictures traced to displays by hash.
- **Optional extra** `[talk]` (pypdf, python-pptx).

## 0.4.2 (unreleased; pre-release `0.4.2.dev0`): spend guard
- **`steward.spend.guard` / `record`** (library) and **`steward spend check | record | status`** (CLI).
 - Refusals:
 - past the repository cap (`[spend] cap`);
 - beyond the signed budget (`USD 20 calls=200`) or its call ceiling;
 - without a verified `spend` authorization, or after its expiry;
 - at an unknown price, unless authorized as `unknown-price calls=N`;
 - always when `STEWARD_NO_PAID_CALLS=1`.
 - Estimates and actual usage are recorded apart, with price sources; the provider's bill is authoritative.
- **R-34 `spend.ledger`:** each call's authorization verifies (judged at the time of the call); the committed total is
 within the cap; actual usage without an estimate is listed.
- **`no-paid-tests` skill:** how the guard is used.

## 0.4.1 (unreleased; pre-release `0.4.1.dev0`): signed authorizations
- **`steward authorize prepare | sign | verify | list | keys | anchor`.**
 - The payload (`steward-authorization/1`) names the exact object (a SHA-256), action, scope, budget, expiry,
 policy baseline and nonce. It is signed as an annotated git tag with the human's SSH key.
 - **Verification:**
 - signers are read from `allowed_signers` **at the baseline ref**;
 - `git verify-tag` checks the signature;
 - strict payload;
 - repository, action, recomputed object, expiry;
 - the baseline must be an ancestor;
 - revocation list at the baseline;
 - single-use nonces are consumed in `development/authorizations.jsonl`.
- **R-33 `policy.baseline`:** policy files that differ from the baseline FAIL unless a verified `policy.change`
 names their bundle hash. Signer key types are reported; `sk-*` keys count as hardware-backed.
- **Ledger anchors:** `steward authorize anchor runs` → signed `steward/anchor/<ledger>/<seq>` tags. R-31 then detects
 a truncated tail or a rewritten ledger (FAIL).
- **`task-lifecycle` skill:** the approval flow; agents never sign for the human.

## 0.4.0 (unreleased; pre-release `0.4.0.dev0`): `steward run`
- **`steward run [limits] [--slot] [--input/--output/--param/--seed/--estimate-min] -- CMD`:**
 - watchdog over the whole process tree (wall time, memory, hang, free disk): SIGTERM, a 5 s grace, then SIGKILL;
 exit 124;
 - concurrency slots (exit 75, or `--wait`);
 - output copied to a log;
 - `--recover` marks orphaned runs as interrupted.
- **Run records** in a hash-chained ledger (`development/runs.jsonl`): command, git state and diff hash, inputs,
 parameters, seed, environment (Python, platform, CPU, thread variables, lock-file hashes), limits, estimate vs
 actual, outcome, peak memory, output and log hashes.
- **Ledgers:** append-only, hash-chained, `flock`-serialised, fsynced. `steward ledger recover` quarantines a torn
 tail; nothing is deleted.
- **Rules:**
 - R-31 `ledger.integrity`: edits, gaps and broken chains → FAIL; torn tail → INCOMPLETE; a missing anchor is a
 stated limit (deviation V6);
 - R-32 `run.records`: unfinished runs → INCOMPLETE; failed and killed runs are retained and listed; outputs
 changed since their run are listed.
- **Dependency:** psutil (D7).
- **Documented limit, tested:** processes that leave the tree (double fork with `setsid`) are not supervised.

## 0.3.0 (unreleased; pre-release `0.3.0.dev0`): PresentationKit
- **`[talk.<name>]` in `steward.toml/0.2`.** The talk plan `talk.toml` (schema `steward.talk/0.1`) records:
 - stage, confirmed by a human;
 - purpose, audience, duration and feedback mode;
 - outline;
 - claims with status and evidence;
 - style overrides.
- **Taxonomy and patterns as data:**
 - six stages with claim ceilings;
 - twelve purposes and four feedback modes;
 - six structural patterns, with feedback roles and limitations added by stage.
- **Rules R-21 – R-29:**

 | Rule | Checks |
 |---|---|
 | R-21 | Plan valid |
 | R-22 | Stage confirmed |
 | R-23 | Claim ceiling: validated or published claims need evidence |
 | R-24 | Slide numbers from the paper's values registry |
 | R-25 | Limitations from the evaluation stage on |
 | R-26 | Structure matches the feedback intent |
 | R-27 | Figures from declared, current displays |
 | R-28 | Slide budget, frame overflow, palette contrast |
 | R-29 | Strong wording listed for review |
- **Commands:**
 - `steward init --talk NAME`;
 - `steward talk plan [NAME] [--write-outline]`;
 - `steward talk prefs [NAME] [--compact] [--set KEY VALUE --layer …]`: layered style preferences (talk → project →
 context → global), with provenance; written only by the explicit `--set`.
- **Skills (talk kit):** `presentation-planning`, `presentation-building`, `presentation-review`.
- **The example** gains a Beamer progress update (stage `development`, feedback `targeted`) that shares the paper's
 values and displays.

## 0.2.3 (unreleased; pre-release `0.2.3.dev0`): venue rules, citations, submission manifest
- **R-13 `paper.venue`:** machine-checkable venue rules, INCOMPLETE in draft mode and FAIL in final mode:
 - page limits on the built PDF (total; main text up to `main_ends_at`);
 - abstract and title word counts;
 - required sections and declarations;
 - double-blind anonymity scan of sources, PDF text and PDF author metadata, from a private list (the report never
 prints the terms);
 - figure formats and raster resolution (Pillow).

 Missing sources, unspecified rules and missing tools → UNKNOWN.
- **R-14 `paper.citations`** (LaTeX/BibTeX):
 - a dependency-free `.bib` reader;
 - missing entries, duplicate keys, duplicate DOIs and malformed DOI / PMID / arXiv identifiers → FAIL;
 - unused entries and entries without identifiers are listed;
 - verification counts are reported. Existence is not verified in this version.
- **`steward paper manifest [NAME]`:** a submission record listing every file with its size and SHA-256, plus the git
 state.
- **DOCX** (secondary): placeholders (R-09) and required headings (R-13) via pandoc; other checks report UNKNOWN or
 N/A.
- **Skills:** `manuscript-drafting`, and `manuscript-review` (objective results kept apart from recommendations;
 response-to-reviewers procedure).

## 0.2.2 (unreleased; pre-release `0.2.2.dev0`): displays
- **Display manifest** `paper/displays.toml` (schema `steward.displays/0.1`). Each figure or table declares its
 script, inputs, parameters, output and label.
- **`steward paper displays [NAME] [--record]`** writes `displays.lock` with script, input and output hashes after a
 build.
- **R-11 `paper.displays`:**
 - stale displays (script, inputs, parameters or output changed since recorded);
 - missing scripts, outputs or inputs;
 - displays not cited or not included;
 - an unrecorded build;
 - figures included with no manifest entry (draft: INCOMPLETE; final: FAIL).
- **Skill `figures-and-tables`.**
- **Generated files are excluded** from the bare-number scan: the values file and display outputs.
- **Growth guard for skill budgets:**
 - every bundle budget names its decision, which is checked against DECISIONS.md;
 - per-skill descriptions are capped at 35 words;
 - a warning at 90 %;
 - the core budget is 300 words.
- **The example** builds a table and a TikZ figure from the split files with `analysis/make_displays.py`.

## 0.2.1 (unreleased; pre-release `0.2.1.dev0`): values registry
- **Values registry** `paper/values.toml` (schema `steward.values/0.1`). Each value comes from one source:
 - a JSON pointer into a `.json` or `.toml` file;
 - a CSV cell;
 - a row count or unique count;
 - or `derive` (arithmetic on other keys).

 `[[assert]]` declares relations that must hold between values.
- **`steward paper values [NAME] [--write]`:** prints every value, and writes `values.tex` (`\val{key}`),
 `_variables.yml` (Quarto) or `values.json`.
- **R-10 `paper.values`:**
 - values recompute from their sources; the generated file is current; every key used in the text exists;
 - unregistered bare numbers in the LaTeX body are listed (heuristic) and block in final mode, unless marked
 `% literal-ok`;
 - sentinels and missing sources give INCOMPLETE or UNKNOWN, never a guessed value.
- **R-15 `paper.consistency`:** declared assertions hold (with optional tolerance).
- **Skill bundles (H2):** `steward init --skills DIR --kits core,paper`, with per-bundle description budgets in
 `skills/BUNDLES.toml`.
- **Skill `number-crosscheck`.**
- **The example paper** takes every number from the registry: donors, samples and splits from the data files;
 bootstrap settings and threshold from the contract.

## 0.2.0 (unreleased; pre-release `0.2.0.dev0`): PaperKit, first slice
- **Config:** schema `steward.toml/0.2` with `[paper.<name>]` tables; 0.1 configs are still accepted.
- **Rules:**
 - R-08 `paper.spec_valid`: paper spec and venue profile;
 - R-09 `paper.placeholders`: draft vs final mode; comments scanned in final mode;
 - R-12 `paper.build`: LaTeX log, covering undefined references or citations, duplicate labels, errors, reruns and
 overfull boxes.
- **R-07 v2:** private terms inside PDF text (Poppler `pdftotext`, or `pypdf`); unreadable PDFs → UNKNOWN.
- **CLI:** `steward check --final`; `steward init --paper [NAME]` (LaTeX skeleton, spec, venue profile, bib).
- **Skills:** `paper-kit`, `submission-readiness`.
- **Optional extra** `[paper]` (pypdf, Pillow).
- **Example:** a synthetic LaTeX preprint built reproducibly (`SOURCE_DATE_EPOCH`).

## 0.1.1 – 0.1.3 (unreleased; developed together, pre-release `0.1.3.dev0`)
- Skills added:
 - `signature-and-attribution`, `negative-results` (0.1.1);
 - `run-estimate`, `no-paid-tests` (0.1.2);
 - `change-impact`, advisory (0.1.3).
- Every skill starts with a one-line statement of why it was loaded (DESIGN_v0.5 §3.3).
- All skill descriptions were shortened to stay within the always-loaded budget: 248 of 250 words for nine skills.
- The language lint also flags advice to skip verification, or to trade it for tokens or time (invariant A7).

## 0.1.0 (unreleased)
- `steward init`: scaffold `steward.toml`, development templates, `.gitignore` and AGENTS.md blocks, optional skills.
 It never overwrites.
- `steward check`:
 - rules R-01 … R-07: config, benchmark contracts, prior-work records, private-term denylist;
 - five statuses with all counts always shown, and gate decisions kept separate from the summary;
 - `--summary` gives compact output that lists every non-PASS result;
 - `--output` saves the full JSON report.
- `steward report`: Markdown, text or summary rendering of a saved report; `--rule` / `--subject` fetch one result's
 evidence.
- Four Agent Skills: `using-steward`, `task-lifecycle`, `benchmark-contract`, `prior-work-grounding`.
- `--summary` and `report --rule/--subject` (F1); footprint budgets (F2); gate presets in the config template (F3).
- Synthetic example: `examples/toy-expression-benchmark`.
- JSON Schemas for the config, contract, prior-work record and report.
- Tooling: language lint, footprint budgets, schema regeneration check.
