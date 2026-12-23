"""A synthetic plan with every built-in card, in the style of a spot-the-mistake quiz. Everything in it is invented."""

PLAN = '''schema = "steward.video/0.1"
purpose = "public-communication"
audience = "public"
stage = "development"
stage_source = "confirmed"
duration_s = 60
duration_tolerance_s = 5
'''
SCENES = [
    ("open", "narrative", "Three mistakes hide in this study. Can you spot them?", ["Spot the mistakes", "A made-up study", "Three hidden mistakes"], 'card = "title"'),
    ("leak", "quiz", "Look closely. What is wrong here? Donor seven is in both groups.",
     ["Round one", "What's wrong here?", "Leaked donor", "Train | D01 D12 D05 D09 D03 D07 D14 D02 D11 D06 D16 D04", "Test | D08 D15 D10 D13 D17 D07 D18 D19"],
     'card = "grid"\ntag = "Round one"\nmark = ["D07"]\ntone = "bad"'),
    ("wrong", "quiz", "Does the text match the file? No. The file says less.",
     ["Does it match?", "Wrong number", "Abstract | Our invented model reached an AUROC of {i:0.94} on the held-out donors.", "results.json | auroc: {i:0.81} | split: held-out | donors: {i:19}"],
     'card = "document"\nmark = ["0.94", "0.81"]\ntone = "bad"'),
    ("fake", "quiz", "Which reference is real? The second one does not exist.",
     ["Which one is real?", "One is made up", "An invented paper about seedlings and light | A. Example, B. Sample | Journal of Examples, {i:2024} | doi:10.5555/12345678",
      "Another invented paper with a title that goes on for a while | C. Nobody | Journal of Nothing, {i:2025} | doi:10.5555/87654321"],
     'card = "reference"\nmark = ["Another"]\ntone = "bad"'),
    ("budget", "narrative", "Four runs. One went over the limit.", ["Over the budget", "Run A | {i:3.1} | hours", "Run B | {i:4.4} | hours", "Run C | {i:9.7} | hours", "Run D | {i:2} | hours", "Budget | {i:6} | hours"],
     'card = "bars"\nlimit = "Budget"\nreveal_sentence = 2\ntone = "bad"\nstamp = "cross"'),
    ("size", "narrative", "Two numbers to remember.", ["At a glance", "Donors | {i:19} | in both groups", "Repeats | {i:3} | for each donor"], 'card = "numbers"'),
    ("caught", "narrative", "Leaked donor. Wrong number. Fake citation.", ["All three caught", "Leaked donor | split", "Wrong number | results", "Fake citation | references"], 'card = "checklist"\nsign = "cross"'),
    ("end", "narrative", "Try it yourself.", ["Thanks for playing", "Code | An invented repository | https://example.org/code", "Voice | AI-generated"], 'card = "end"'),
]


def plan() -> str:
    out = PLAN
    for i, (sid, kind, said, screen, _) in enumerate(SCENES):
        out += f'\n[[scenes]]\nid = "{sid}"\nkind = "{kind}"\nstart_s = {i * 7}\nend_s = {i * 7 + 7}\n'
        if kind == "quiz":
            out += f"question_end_s = {i * 7 + 1}\nanswer_at_s = {i * 7 + 5}\nmin_pause_s = 3\n"
        out += f'narration = "{said}"\non_screen = [{", ".join(chr(34) + t + chr(34) for t in screen)}]\n'
        out += 'representation = "invented-data"\nlabel = "Invented example"\nno_claims_reason = "Invented for this example."\n'
    return out + '''
[disclosures]
altered_content_answer = "no"
ai_voice = { used = true, text = "The voice is AI-generated." }
ai_visuals = { used = false }
own_interest = { used = false }

[[outputs]]
file = "cards-9x16.mp4"
format = "9:16"
size = [270, 480]
fps = 10

[[outputs]]
file = "cards-16x9.mp4"
format = "16:9"
size = [480, 270]
fps = 10
'''


def look() -> str:
    return 'schema = "steward.video_look/0.1"\n' + "".join(f'\n[[scenes]]\nid = "{s[0]}"\n{s[4]}\n' for s in SCENES)
