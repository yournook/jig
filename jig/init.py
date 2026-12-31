"""Writing the files of settings for the first time, from those in `templates/`."""

from . import install, project, settings, ways
from .run import Refused


def init(folder, for_person, dry):
    """Writes the files of settings with comments, those that are not there yet."""
    if for_person:
        files = {project.person_file(): ways.text("templates", "config.toml")}
    else:
        p = project.find(folder, lenient=True)
        text = (
            ways.text("templates", "jig.toml")
            .replace("{base}", install._toml(p.settings.base))
            .replace("{name}", p.clone.name)
        )
        files = {p.clone / "jig.toml": text, p.clone / settings.GOALS: ways.text("templates", "goals.md")}
    new = {file: text for file, text in files.items() if not file.exists()}
    if not new:
        raise Refused(
            f"NOT WRITTEN: {' and '.join(map(str, files))} {'is' if len(files) == 1 else 'are'} there already"
        )
    for file, text in new.items():
        if dry:
            print(f"would write {file}:\n{text}")
            continue
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        print(f"wrote {file}. Read it, and change what does not fit")
    if not for_person and not dry:
        print("Agents are told the goals once no <...> is left in them. Then: jig allow, jig install, and jig guide")
