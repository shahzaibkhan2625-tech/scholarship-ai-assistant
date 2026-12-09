"""The 006 page-set variant of the confirmation world: every record has a programme directory of its own with an intro
page and sibling pages. Only the network, the provider client, the gate and Qdrant are fake (see confirmation_world)."""

from datetime import timedelta

from tests.services.confirmation_world import DEADLINE_SENTENCE, ELIGIBILITY_SENTENCE, NOW, World

ELIGIBILITY_FILE = "Eligibility-Criteria.aspx"
APPLY_FILE = "How-To-Apply.aspx"
OVERVIEW = "The fund supports students."


class PageSetWorld(World):
    """`siblings` maps a file name to (link text, body HTML). Every record gets the same set."""

    def __init__(self, session, monkeypatch, *, siblings=None, intro_body=f"<p>{OVERVIEW}</p>", extra_links="", **kw):
        self.siblings = {
            ELIGIBILITY_FILE: ("Eligibility Criteria", f"<p>{ELIGIBILITY_SENTENCE}</p>"),
            APPLY_FILE: ("How To Apply", f"<p>{DEADLINE_SENTENCE}</p>"),
        } if siblings is None else siblings
        self.intro_body = intro_body
        self.extra_links = extra_links
        self.prompts: list[str] = []
        super().__init__(session, monkeypatch, **kw)

    def directory(self, record) -> str:
        return f"/p/{self.slug(record)}/Pages/"

    def page_url(self, record) -> str:
        return f"https://www.{self.host}{self.directory(record)}default.aspx"

    def sibling_url(self, record, name: str) -> str:
        return f"https://www.{self.host}{self.directory(record)}{name}"

    def detail_html(self, record) -> str:
        links = "".join(f'<a href="{self.directory(record)}{n}">{text}</a>' for n, (text, _) in self.siblings.items())
        return f"<html><body><h1>{record.name}</h1><nav>{links}{self.extra_links}</nav>{self.intro_body}</body></html>"

    def rebuild_pages(self) -> None:
        cards = "".join(
            f'<li class="card"><div class="desc">{r.name}</div><a href="{self.directory(r)}default.aspx"><i></i></a></li>'
            for r in self.records
        )
        self.pages[self.listing_url] = f'<html><body><ul class="cards">{cards}</ul></body></html>'
        for r in self.records:
            self.pages[self.page_url(r)] = self.detail_html(r)
            for name, (text, body) in self.siblings.items():
                self.pages[self.sibling_url(r, name)] = f"<html><body><h2>{text}</h2>{body}</body></html>"

    def reply(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return super().reply(prompt)


def next_day(days: int = 3):
    return NOW + timedelta(days=days)
