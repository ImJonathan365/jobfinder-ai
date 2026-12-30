# Debian 12 security review

Snapshot for the local application and PostgreSQL images on 2026-12-29. The figures apply to installed source package versions in the two running containers. They exclude the host, build stages, the Podman runner, independently distributed executables and TeX support files.

## What needs attention

The [Debian Security Tracker](https://security-tracker.debian.org/tracker/) listed **261 open advisories across 42 source packages**, counting shared packages once. Debian urgency and CVSS are separate measures. No open entry had an assigned medium or high Debian urgency in this comparison. An unassigned rating leaves the risk unresolved.

| Debian status | Count | Recommended action |
| --- | ---: | --- |
| Open, low urgency | 1 | [CVE-2016-2781](https://security-tracker.debian.org/tracker/CVE-2016-2781) concerns a local use of `chroot --userspec` in coreutils. The project launchers do not invoke this operation. Debian marks the Bookworm issue as minor and ignored. Retain the non-root application and dropped capabilities. |
| Open, unimportant | 63 | Follow Debian updates. Reassess applicability when changing the image, runtime privileges or exposed interfaces. |
| Open, urgency not yet assigned | 197 | Check affected binaries, upstream advisories and reachable operations before prioritizing remediation. Start with shared libraries and components handling untrusted input. Do not treat these entries as low severity. |
| Undetermined, urgency not yet assigned | 1 additional | [CVE-2025-8941](https://security-tracker.debian.org/tracker/CVE-2025-8941) for PAM appears in OSV. Debian listed the installed Bookworm version as undetermined. Track it separately from the 261 open issues. |

[OSV](https://osv.dev/) reported matches for 26 of 69 application sources and 38 of 99 database sources. The inventory contained 100 distinct name/version pairs. OSV and Debian differ in coverage and status. Do not add the OSV count to the Debian columns. Neither the presence of a source package nor the number of advisories establishes exploitability in JobFinder AI. No newer applicable Bookworm fix was identified by the version comparison for the matched tracker entries. This does not rule out fixes upstream or in later releases.

## Installed packages with open entries

App means the FastAPI runtime. DB means the PostgreSQL image. Each package links to its current Debian record. The last three columns count open Debian entries by urgency.

| Source package | Installed version | Image | OSV | Low | Unimportant | Unassigned |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| [acl](https://security-tracker.debian.org/tracker/source-package/acl) | `2.3.1-3` | Both | 2 | 0 | 0 | 2 |
| [apparmor](https://security-tracker.debian.org/tracker/source-package/apparmor) | `3.0.8-3` | DB | 1 | 0 | 1 | 0 |
| [apt](https://security-tracker.debian.org/tracker/source-package/apt) | `2.6.2` | Both | 1 | 0 | 1 | 0 |
| [attr](https://security-tracker.debian.org/tracker/source-package/attr) | `1:2.5.1-4` | Both | 1 | 0 | 0 | 1 |
| [bash](https://security-tracker.debian.org/tracker/source-package/bash) | `5.2.15-2` | Both | 0 | 0 | 1 | 0 |
| [bzip2](https://security-tracker.debian.org/tracker/source-package/bzip2) | `1.0.8-5` | Both | 1 | 0 | 0 | 1 |
| [coreutils](https://security-tracker.debian.org/tracker/source-package/coreutils) | `9.1-1` | Both | 5 | 1 | 4 | 0 |
| [cryptsetup](https://security-tracker.debian.org/tracker/source-package/cryptsetup) | `2:2.6.1-4~deb12u2` | DB | 6 | 0 | 0 | 6 |
| [cyrus-sasl2](https://security-tracker.debian.org/tracker/source-package/cyrus-sasl2) | `2.1.28+dfsg-10+deb12u1` | DB | 1 | 0 | 1 | 0 |
| [dash](https://security-tracker.debian.org/tracker/source-package/dash) | `0.5.12-2` | Both | 2 | 0 | 2 | 0 |
| [diffutils](https://security-tracker.debian.org/tracker/source-package/diffutils) | `1:3.8-4` | Both | 1 | 0 | 1 | 0 |
| [dpkg](https://security-tracker.debian.org/tracker/source-package/dpkg) | `1.21.23` | Both | 1 | 0 | 0 | 1 |
| [gcc-12](https://security-tracker.debian.org/tracker/source-package/gcc-12) | `12.2.0-14+deb12u1` | Both | 7 | 0 | 1 | 6 |
| [glibc](https://security-tracker.debian.org/tracker/source-package/glibc) | `2.36-9+deb12u15` | Both | 31 | 0 | 7 | 24 |
| [gnupg2](https://security-tracker.debian.org/tracker/source-package/gnupg2) | `2.2.40-1.1+deb12u2` | Both | 5 | 0 | 1 | 4 |
| [gnutls28](https://security-tracker.debian.org/tracker/source-package/gnutls28) | `3.7.9-2+deb12u7` | Both | 9 | 0 | 6 | 3 |
| [gzip](https://security-tracker.debian.org/tracker/source-package/gzip) | `1.12-1` | Both | 2 | 0 | 0 | 2 |
| [icu](https://security-tracker.debian.org/tracker/source-package/icu) | `72.1-3+deb12u1` | DB | 1 | 0 | 0 | 1 |
| [iptables](https://security-tracker.debian.org/tracker/source-package/iptables) | `1.8.9-2` | DB | 1 | 0 | 1 | 0 |
| [krb5](https://security-tracker.debian.org/tracker/source-package/krb5) | `1.20.1-2+deb12u5` | DB | 31 | 0 | 4 | 27 |
| [less](https://security-tracker.debian.org/tracker/source-package/less) | `590-2.1~deb12u2` | DB | 2 | 0 | 0 | 2 |
| [libgcrypt20](https://security-tracker.debian.org/tracker/source-package/libgcrypt20) | `1.10.1-3+deb12u1` | Both | 2 | 0 | 2 | 0 |
| [libseccomp](https://security-tracker.debian.org/tracker/source-package/libseccomp) | `2.5.4-1+deb12u1` | Both | 0 | 0 | 0 | 7 |
| [libtasn1-6](https://security-tracker.debian.org/tracker/source-package/libtasn1-6) | `4.19.0-2+deb12u1` | Both | 1 | 0 | 0 | 1 |
| [libxml2](https://security-tracker.debian.org/tracker/source-package/libxml2) | `2.9.14+dfsg-1.3~deb12u6` | DB | 18 | 0 | 3 | 15 |
| [libxslt](https://security-tracker.debian.org/tracker/source-package/libxslt) | `1.1.35-1+deb12u4` | DB | 3 | 0 | 1 | 2 |
| [llvm-toolchain-19](https://security-tracker.debian.org/tracker/source-package/llvm-toolchain-19) | `1:19.1.7-3~deb12u1` | DB | 3 | 0 | 2 | 1 |
| [lvm2](https://security-tracker.debian.org/tracker/source-package/lvm2) | `2.03.16-2` | DB | 1 | 0 | 1 | 0 |
| [ncurses](https://security-tracker.debian.org/tracker/source-package/ncurses) | `6.4-4` | Both | 3 | 0 | 0 | 3 |
| [openldap](https://security-tracker.debian.org/tracker/source-package/openldap) | `2.5.13+dfsg-5` | DB | 6 | 0 | 5 | 1 |
| [openssl](https://security-tracker.debian.org/tracker/source-package/openssl) | `3.0.22-1~deb12u2` | Both | 8 | 0 | 1 | 7 |
| [p11-kit](https://security-tracker.debian.org/tracker/source-package/p11-kit) | `0.24.1-2` | Both | 2 | 0 | 0 | 2 |
| [pam](https://security-tracker.debian.org/tracker/source-package/pam) | `1.5.2-6+deb12u3` | Both | 4 | 0 | 1 | 2 |
| [perl](https://security-tracker.debian.org/tracker/source-package/perl) | `5.36.0-7+deb12u4` | Both | 15 | 0 | 2 | 13 |
| [shadow](https://security-tracker.debian.org/tracker/source-package/shadow) | `1:4.13.1+dfsg1-0+deb12u1` | Both | 2 | 0 | 2 | 1 |
| [sqlite3](https://security-tracker.debian.org/tracker/source-package/sqlite3) | `3.40.1-2+deb12u2` | Both | 55 | 0 | 3 | 52 |
| [systemd](https://security-tracker.debian.org/tracker/source-package/systemd) | `252.39-1~deb12u2` | Both | 6 | 0 | 4 | 2 |
| [sysvinit](https://security-tracker.debian.org/tracker/source-package/sysvinit) | `3.06-4` | Both | 0 | 0 | 1 | 0 |
| [tar](https://security-tracker.debian.org/tracker/source-package/tar) | `1.34+dfsg-1.2+deb12u1` | Both | 4 | 0 | 2 | 3 |
| [util-linux](https://security-tracker.debian.org/tracker/source-package/util-linux) | `2.38.1-5+deb12u4` | Both | 3 | 0 | 2 | 1 |
| [xz-utils](https://security-tracker.debian.org/tracker/source-package/xz-utils) | `5.4.1-1+deb12u2` | Both | 0 | 0 | 0 | 3 |
| [zlib](https://security-tracker.debian.org/tracker/source-package/zlib) | `1:1.2.13.dfsg-1+deb12u1` | Both | 1 | 0 | 0 | 1 |

## Maintenance procedure

1. Recheck monthly, before each release and when a relevant security bulletin appears. For a high-impact, reachable issue, assess containment and a patched image immediately. Keep the database private, the application on loopback and Codex isolated. If a required fix is unavailable, restrict the affected operation until reviewed.
2. Inventory the running containers using the commands below. Compare the exact source names and versions with [Debian's JSON feed](https://security-tracker.debian.org/tracker/data/json) under `releases.bookworm`. Count `open` by `urgency`, track `undetermined` separately and compare any nonzero `fixed_version` with Debian version ordering (`dpkg --compare-versions`). Cross-check OSV using the `Debian:12` ecosystem. The first comparison matched 68 source/version pairs to tracker records. Missing entries do not certify safety.
3. Review the actual installed binary and its use before assigning exposure. In particular, the SQLite source count does not mean the project uses SQLite as its database. Follow [PostgreSQL 17 security updates](https://www.postgresql.org/support/security/17/) separately from Debian package tracking.
4. For an applicable fix, update the reviewed image tag and digest together in the Dockerfile or Compose file. Keep PostgreSQL on the same major version unless a separate migration is approved. Avoid modifying packages inside a running container.
5. Rebuild in an isolated project. Repeat the [Compose checks](DEPLOYMENT.md#isolated-integration-tests), PDF generation, backup and restore, health and [Codex isolation tests](AI_INTEGRATION.md#rootless-podman-probe). Back up the regular installation before deploying. Retain the previous image references and a verified recovery copy.

```sh
for service in app db
do
  printf '%s\n' "$service"
  docker compose exec -T "$service" dpkg-query -W -f='${source:Package} ${source:Version}\n' | sort -u
done
```
