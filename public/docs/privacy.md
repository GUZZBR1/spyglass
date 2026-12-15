# Privacy

What spyglass receives, where it is processed, and how long it is kept. This page states how the service handles data today.

## What you send

- Media files: the images and videos a job labels. A direct link to a media file is downloaded by your machine first, then uploaded; spyglass servers do not fetch the link.
- Job settings: the object names to find, the export format, the frame sampling and the file names and sizes of the inputs.
- Account details: the email address tied to your invite, and the authentication token your CLI sends with each request.

## Where it is processed

Uploaded files go to private storage. Processing runs on spyglass servers, with GPU labeling on Modal using SAM 3. Annotations are model output and are not human reviewed.

Your files are not used to train models.

Do not upload patient information, or other data you are not allowed to share. spyglass does not claim a compliance certification.

## How long it is kept

- Inputs are deleted after processing.
- Finished job metadata and result files are removed after about 24 hours. Download the dataset within that time.
- A minimal idempotency record (key and final state, no file names or concepts) can remain while a later retry still holds results.
- The billing ledger is retained for billing history.

## Tokens and local config

The server stores a SHA-256 hash of your token, not the token itself. See [Authentication](/docs/authentication) and [auth.md](/auth.md).

On your machine, `spyglass join` and `spyglass login` save the API address and the token in `~/.config/spyglass/config.json`, created with permissions `0600` so only your user can read it. `spyglass logout` revokes the token on the server and deletes the local config file. See [Configuration](/docs/configuration).

## This website

This website uses Vercel Analytics.

## Access and contact

spyglass is in private beta, and access is by invitation. Access requests start on the [home page](/). No contact email is published.

See [Concepts](/docs/concepts) for the short version of how your data is handled, and the [FAQ](/docs/faq) for retention answers.
