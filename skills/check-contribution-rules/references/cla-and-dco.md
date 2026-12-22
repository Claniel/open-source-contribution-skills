# CLA and DCO in plain words

This is orientation, not legal advice.

## DCO: developer certificate of origin

A short public text, the same for every project:
[developercertificate.org](https://developercertificate.org/). By signing off,
the person states that one of these is true:

* they created the contribution, in whole or in part, and have the right to
  submit it under the project's license
* it is based on earlier work under a suitable license that lets them submit it
* somebody else who can certify this gave it to them, and they did not change it

They also agree that the contribution and the sign-off, with name and email
address, are public and stay public.

The sign-off is a line at the end of each commit message:

```text
Signed-off-by: Name <address>
```

`git commit -s` adds it with `user.name` and `user.email`. The address has to
match the commit author, or the check fails. To add it later, after the person agreed:

```bash
git commit --amend -s --no-edit          # the last commit
git rebase --signoff origin/main         # all commits of the branch
git push --force-with-lease              # their own branch only
```

An agent must not sign off on its own decision. The Linux kernel says it in one
line: "AI agents MUST NOT add Signed-off-by tags. Only humans can legally certify
the Developer Certificate of Origin (DCO)"
([source](https://docs.kernel.org/process/coding-assistants.html)). Other
projects have their own rules, for example a separate trailer for AI help.

To keep a private address private, the person can use the
`ID+LOGIN@users.noreply.github.com` address from their GitHub email settings.
Some projects do not accept it for sign-offs.

## CLA: contributor license agreement

A contract between the person (or their employer) and the project or company
behind it. The text differs from project to project. Typically it grants a
license to use the code, sometimes including patents or the right to change the
license later. Some transfer the copyright.

* A bot comments on the pull request with a link. Until it is signed, the check
  stays red and nobody reviews.
* An individual CLA covers private work. Work done on paid time or with company
  equipment may need the corporate one, signed by the employer.
* It may ask for a real name, an address or a signature. That is personal data,
  and only the person decides about giving it.

What an agent can do: find the text, summarize it, point out parts that go
further than a license. What it must not do: open the link and agree.

If the person does not want to sign, that is fine. They can describe the fix in
the issue without code, and somebody else can write it.
