"""b.sct: clone-core prints core's path (the default root, or ~/projects/box_admin on an older box) and CLAUDE.md steps 2 and 4 use it."""

import pathlib, re, shutil, subprocess, sys, tempfile, unittest

sys.dont_write_bytecode = True
REPO = pathlib.Path(__file__).resolve().parent.parent
URL = "https://github.com/gabemahoney/box-admin-core.git"


def said(text, *patterns):
    """All patterns must describe one decision sentence, preserving backticked commands."""
    text = re.sub(r"`[^`]*`", lambda m: m.group(0).replace(". ", "\0"), text)
    return any(all(re.search(pattern, sentence, re.I) for pattern in patterns)
               for sentence in re.split(r"(?<=\.)\s+", text))


class CloneCoreRootTest(unittest.TestCase):
    def run_clone_core(self, tmp, cores, root=None, git_exit=0):
        """Run clone-core with HOME=<tmp>/home, each core holding a .git dir, stub git exiting git_exit;
        returns (exit code, stdout, stderr, git arguments)."""
        home, bin_ = tmp / "home", tmp / "bin"
        home.mkdir()
        for core in cores:
            (core / ".git").mkdir(parents=True)
        bin_.mkdir()
        (bin_ / "git").write_text(f'#!/bin/sh\necho "$@" > "{tmp}/git.args"\nexit {git_exit}\n')
        (bin_ / "git").chmod(0o755)
        env = {"HOME": str(home), "PATH": f"{bin_}:/usr/bin:/bin", "GH_TOKEN_PERSONAL": "stub",
               "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"}
        if root:
            env["BOX_ADMIN_ROOT"] = str(root)
        r = subprocess.run(["bash", str(REPO / "clone-core")], env=env, capture_output=True, text=True)
        args = tmp / "git.args"
        return r.returncode, r.stdout, r.stderr, args.read_text() if args.exists() else ""

    def test_core_path_follows_root_resolution(self):
        new, old = "home/projects/sysadmin-project/box_admin_dev/box_admin_core", "home/projects/box_admin/box_admin_core"
        cases = [  # (name, cores, BOX_ADMIN_ROOT, expected core, cloned); paths under tmp
            ("BOX_ADMIN_ROOT wins", [new, old], "r", "r/box_admin_core", True),
            ("new default beats old", [new, old], None, new, False),
            ("older box", [old], None, old, False),
            ("no core: clones to default", [], None, new, True),
        ]
        for name, cores, root, expected, cloned in cases:
            with self.subTest(name), tempfile.TemporaryDirectory() as d:
                tmp = pathlib.Path(d).resolve()
                code, out, err, git = self.run_clone_core(tmp, [tmp / c for c in cores], root and tmp / root)
                self.assertEqual(code, 0)
                self.assertEqual(out, f"{tmp / expected}\n")
                if cloned:
                    self.assertTrue(git.endswith(f"clone -q {URL} {tmp / expected}\n"), git)
                else:
                    self.assertEqual(git, "")
                    # b.3ak: finding a checkout must not imply it is current; setup owns the fetch.
                    self.assertTrue(said(err, r"(?:not|no|without|defer)[^.\n]*fetch",
                                         r"setup[^\n]*box_pull|box_pull[^\n]*setup"), err)
                if expected == old:
                    self.assertTrue((tmp / old / ".git").is_dir())
                    self.assertFalse((tmp / new).parent.exists())
                self.assertEqual("migration pending" in err.lower(), expected == old)
                if expected == old:
                    self.assertRegex(err, r"(?i)setup_box.*approv")

    def test_old_location_is_documented_as_pending_setup_box_approval(self):  # b.6wi
        for name in ("clone-core", "README.md"):
            with self.subTest(name=name):
                text = (REPO / name).read_text()
                if name == "clone-core":  # a runtime warning cannot repair the header's promise
                    text = "\n".join(line for line in text.splitlines() if line.startswith("#"))
                text = next(p for p in text.split("\n\n") if "~/projects/box_admin" in p)
                self.assertTrue(re.search(r"(?is)(?:until|pending)[^.]*setup_box[^.]*(?:approv|\bOK\b)", text),
                                f"{name}: describe the old location as pending setup_box approval")

    def test_failed_clone_exits_non_zero_without_a_core_path(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err, git = self.run_clone_core(pathlib.Path(d).resolve(), [], git_exit=1)
            self.assertNotEqual(code, 0)
            self.assertNotIn("box_admin_core", out)
            self.assertTrue(git)


class ClaudeMdRootTest(unittest.TestCase):
    def test_step_five_starts_with_core_owner_contact_and_keeps_the_pr_loop(self):  # b.aan
        step = " ".join(self.step(5).split("\n## Update\n", 1)[0].split())
        opening = step.split("read-only intake", 1)[0]
        self.assertTrue(said(opening, r"follow|use|apply", r"setup_box/SKILL\.md", r"Owner contact first"))
        for phrase in ("read-only intake", "poll loop", "review the owner's setup PR", "merges",
                       "from the top", "Slack credentials", "human commands"):
            self.assertIn(phrase, step)

    def test_setup_refreshes_before_using_core_instructions(self):
        # b.3ak: a fresh entry must refresh an old core before installing/reading its onboarding.
        setup = (REPO / "CLAUDE.md").read_text().split("\n## Update\n", 1)[0]
        found = re.search(r'`(BOX_ADMIN_ROOT="\$\{C%/\*\}" "\$C/box_pull")`', setup)
        self.assertIsNotNone(found, "entry setup needs a normal box_pull compatibility preflight")
        self.assertLess(setup.index('set `C="<that path>"`'), found.start())
        for action in ('mkdir -p ~/.claude/skills', 'python3 "$C/bootstrap"'):
            self.assertLess(found.start(), setup.index(action), f"refresh must precede {action}")
        preflight = setup[setup.index('set `C="<that path>"`'):setup.index('mkdir -p ~/.claude/skills')]
        for patterns in ((r"before fetching", r"release lock", r"held.lock"),
                         (r"unfinished migration", r"stops dependent setup")):
            self.assertTrue(said(preflight.split("`" + found.group(1) + "`", 1)[0], *patterns), patterns)
        # Exit zero can include refusals; retain their causes and completed moves before stopping.
        for patterns in ((r"exit 0", r"stop on any `left:` row", r"exact cause", r"except `left: missing`", r"declared Layer Clone"),
                         (r"\bcore\b", r"\bentry\b", r"require.*checkout rows", r"each `current`\s+or\s+`updated`",
                          r"detected layer|layer's row when one is detected"),
                         (r"missing (?:required )?rows", r"non.?zero exit", r"incomplete output", r"stop setup", r"completed ranges"),
                         (r"require", r"final (?:single|one)", r"`layer:` type", r"existing boxes"),
                         (r"re-?read", r"entry CLAUDE\.md", r"setup_box SKILL\.md", r"after the pull")):
            with self.subTest(contract=patterns):
                self.assertTrue(said(preflight, *patterns), patterns)
        # Only declared Layer Clones are exempt: the detected layer names their configuration, not an exempt checkout.
        exception = re.search(r"(?i)\bexcept\s+`left: missing`(.*?)(?:\.\s|$)", preflight)
        self.assertIsNotNone(exception)
        targets = re.sub(r"(?i)declared Layer Clone|detected layer(?:'s)?", "", exception.group(1))
        self.assertNotRegex(targets, r"(?i)\b(?:core|entry|layer)\b")

    def test_core_without_executable_box_pull_stops_before_legacy_setup(self):
        # b.3ak: an old core cannot supply its own new preflight; never hand off to its stale code.
        setup = (REPO / "CLAUDE.md").read_text().split("\n## Update\n", 1)[0]
        guard = re.search(r'(?:\[\[?|test)\s+(?:!\s+)?-x\s+"\$C/box_pull"', setup)
        self.assertIsNotNone(guard, "entry must reject a core without executable box_pull")
        self.assertLess(guard.start(), setup.find('BOX_ADMIN_ROOT="${C%/*}" "$C/box_pull"'))
        self.assertTrue(said(setup, r"-x", r"stop", r"too old|predat|cannot refresh|can't refresh", r"## Update",
                             r"never run the old bootstrap/onboarding/setup"))

    def test_no_layer_entry_bootstraps_and_refreshes_before_installing_onboarding(self):
        # b.3ak blocker: entry still requires itself; a missing layer takes the fresh-install branch before onboarding.
        setup = self.step(2)
        for patterns in ((r"No type is allowed only", r"genuinely new installation", r"new-layer request or supplied layer URL",
                          r"none of step 4's existing-box signs"),
                         (r"Only when a layer is detected", r"resolve K", r"with no layer.*no layer-derived K"),
                         (r"\bCore\b", r"invoking entry", r"require.*checkout rows", r"each `current` or `updated`",
                          r"detected layer|layer's row when one is detected"),
                         (r"no-entry exception", r"core setup and update_box", r"never applies to this entry flow"),
                         (r"stop on entry-selection ambiguity", r"even if this entry was selected", r"entry checkout was not selected"),
                         (r"With `layer: none`", r"go directly to step 4", r"bootstrap branch",
                          r"fresh layer-aware preflight before onboarding", r"intake", r"ordinary setup")):
            self.assertTrue(said(setup, *patterns), patterns)
        self.assertLess(setup.index("With `layer: none`"), setup.index("Otherwise install box-onboarding"))
        self.assertTrue(said(self.step(4), r"start a new setup_box run", r"full refresh preflight",
                             r"initial entry result had no layer", r"cannot certify"))

    def test_update_guards_session_source(self):  # b.8ox
        update = (REPO / "CLAUDE.md").read_text().split("\n## Update\n", 1)[1].split("\n## ", 1)[0]
        self.assertEqual(re.findall(r"`(\. ~/\.secrets/session\.bash[^`]*)`", update),
                         [". ~/.secrets/session.bash 2>/dev/null; "])

    def test_update_starts_on_new_commits_or_a_trusted_ask_only(self):  # b.r7j
        update = (REPO / "CLAUDE.md").read_text().split("\n## Update\n", 1)[1].split("\n## ", 1)[0]
        self.assertNotIn("human's own message", update)
        for phrase in ("new upstream commits", "the newest is at least 4 hours old by its commit time",
                       "or at once when the human or the box-admin owner persona", "#sysadmin_general",
                       "your dedicated channel", "Anyone else's request", "changes nothing"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, update)

    def step(self, n):
        text = (REPO / "CLAUDE.md").read_text()
        return re.search(rf"^{n}\. .*?(?=^\d+\. |\Z)", text, re.M | re.S).group()

    def test_steps_2_and_4_take_core_from_clone_core_not_a_fixed_root(self):
        for n in (2, 4):
            with self.subTest(step=n):
                self.assertNotRegex(self.step(n), r"(~|\$HOME)/projects/")
        for phrase in ("core's absolute path is the last line it prints on stdout", 'set `C="<that path>"`'):
            self.assertIn(phrase, self.step(2))

    def test_step_4_hands_root_to_core_scripts(self):
        for cmd in ('`BOX_ADMIN_ROOT="${C%/*}" python3 "$C/new_layer" <type>',
                    '`BOX_ADMIN_ROOT="${C%/*}" python3 "$C/bootstrap" <layer repo URL> <VAR>=<login>`'):
            self.assertIn(cmd, self.step(4))

    def test_step_4_gates_existing_layouts_before_bootstrap(self):  # b.6wi
        # Static guidance guard; the command contracts above still cover new-layer setup.
        guard = self.step(4).split('`BOX_ADMIN_ROOT="${C%/*}" python3 "$C/bootstrap"', 1)[0]
        self.assertRegex(guard, r"(?is)existing.{0,300}setup_box.{0,160}before.{0,40}bootstrap",
                         "Route existing layouts through setup_box before bootstrap can clone destinations.")


if __name__ == "__main__":
    unittest.main()
