from pydantic import BaseModel


class GitHubRepoRead(BaseModel):
    name: str
    html_url: str
    default_branch: str
