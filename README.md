# Catch-up TV & More for Fire TV (unofficial)

A Kodi repository with [Catch-up TV & More](https://github.com/Catch-up-TV-and-More/plugin.video.catchuptvandmore)
and a few fixes for Kodi 21 on Fire TV. Please do not report problems with this build to the original project.

| Patch | Effect | Upstream |
|---|---|---|
| `10-tf1-live-delay` | TF1 plays 60 s behind the live edge | pull request 1848 |
| `20-mycanal-live-source` | Setting for the source of CNews, CStar and Europe 1 | pull request 1849 |
| `30-android-live-freeze` | No frozen picture when switching between live channels | pull request 1850 |
| `40-firetv-defaults` | MyCanal as the default source, 60 s delay for Arte | local |
| `50-network-timeouts` | A lost request no longer freezes live TV: Kodi gives up after 5 s instead of 20 to 30 s | local |

`50-network-timeouts` changes Kodi itself, not only this add-on: it creates `userdata/advancedsettings.xml` if there is
none, and Kodi uses it from its next start. To undo it, go back to another version first, then delete that file.

## How it updates

Every day, the `Update` workflow looks for a new stable release upstream, applies the patches, runs `tests/check.py`
and publishes the result in `repo/`. Kodi then installs it like any other update.

- A patch that is already part of the release is skipped.
- If a patch does not apply or a check fails, the workflow fails and nothing is published.
- Versions start with `10.` because Kodi asks its official repository first: ours must always be higher.

After changing a patch, increase `REVISION` in the same push, otherwise Kodi sees no update.

## Install

Install `repo/repository.dszczyt/repository.dszczyt-1.0.0.zip` in Kodi, then install the add-on **from this repository**,
not from a zip: Kodi only looks for updates in the repository an add-on was installed from.

Going back: in the add-on's page in Kodi, choose another version from the official repository.
