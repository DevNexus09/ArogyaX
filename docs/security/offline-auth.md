# Offline sign-in and data on the device

How the PWA protects what it keeps on a phone or laptop, and where that protection ends (design §7).
Code: `frontend/src/security/`, `frontend/src/auth/session.ts`.

## What is stored, and how

| Data | Where | Form |
|---|---|---|
| Access token (15 min) | page memory only | – |
| Refresh token | IndexedDB | encrypted with the data key |
| Account email, role and language | IndexedDB | plain: needed for the login and lock screens before the data can be opened |
| Profile and notes: personal fields | IndexedDB | encrypted; ids, versions and times stay readable so sync can work |
| Changes waiting to be sent, conflict copies | IndexedDB | encrypted |
| Language, time of last activity | localStorage | plain; nothing personal |
| App files, fonts, images | Cache Storage | plain; **API answers are never cached**, except the public content manifest |

Encryption is AES-GCM-256 with a new random key for each login. New tables opt in with
`registerEncryptedFields(table, fields)`, and the database then refuses to store those fields
unencrypted. Dexie hooks are synchronous and WebCrypto is not, so rows are encrypted just before the
write; the hooks are the safety net.

## Where the key is

- **No PIN (default):** in IndexedDB as a *non-extractable* `CryptoKey`. Page code can use it but
  cannot read its bytes.
- **PIN set (6 digits or more):** only a copy wrapped with PBKDF2-SHA256 (310,000 iterations, random
  salt) is stored. Nothing can be read until the PIN is typed.

After five wrong PINs each further try has to wait: 30 seconds, doubling up to an hour. A forgotten PIN
cannot be recovered. Log out and in again; changes that had not synced are lost, and the app says so.

## Idle lock

The screen locks after 10 minutes without activity, also when the app was closed in between. "Lock
now" locks every open tab and survives a reload. A half-filled note or profile form is kept through
the lock, encrypted and in memory only, so a reload drops it.

| | Online | Offline |
|---|---|---|
| **PIN set** | PIN | PIN |
| **No PIN** | account password | one tap on "Continue" |

**The trade-off in the last cell is deliberate.** The password cannot be checked without the server,
and locking patients out of their own notes in a place without a network would defeat the purpose of
the app. So without a PIN, someone holding an unlocked phone can read the data while it is offline.
Anyone sharing a phone should set a PIN.

## Ending a session

- **Log out** deletes the key and every user table in one transaction, and first warns if changes have
  not synced.
- **Session ended by the server** (expired, revoked, password reset): the user must log in again, but
  the encrypted data stays so unsynced work is not lost. If a different account logs in, the previous
  user's data is wiped before anything is shown. If some of it had not synced, the login page asks
  first.
- **Answer to a token refresh lost** (weak network, page closed): the app repeats the refresh with
  the same request id, and the server replaces the token nobody received. A replaced token sent
  without that id still counts as stolen and ends the session.

## What this does not protect against

- **Malware or a hostile browser extension** on the device, or an XSS hole in our own pages: they can
  use the key just as the app does.
- **Someone copying the whole browser profile when no PIN is set:** the key is copied with it.
- **Someone copying it when a PIN is set** can guess offline. The waiting time does not apply there and
  only PBKDF2 slows them down; six digits is one million guesses. A longer PIN helps far more.
- **An unlocked app in someone else's hands** within the 10 minutes.

## Why the service worker does not sync by itself

Background Sync only wakes open tabs. With none open it does nothing: sending needs the access token
and the data key, which exist only in page memory, and with a PIN set the worker could not read the
data at all. The queue waits, encrypted, and is sent the next time the app opens.
