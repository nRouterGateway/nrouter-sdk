"""Cross-registry release-train invariants.

Package managers store versions differently, but one nRouter SDK generation
must have one public version.  This gate reads the actual distribution
metadata rather than a hand-maintained documentation table.
"""

from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import yaml

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python 3.10 CI
    import tomli as tomllib  # type: ignore[no-redef]


ROOT = Path(__file__).resolve().parents[1]


def _property(path: Path, name: str) -> str:
    for line in path.read_text().splitlines():
        key, separator, value = line.partition("=")
        if separator and key.strip() == name:
            return value.strip()
    raise AssertionError(f"{path.relative_to(ROOT)} has no {name}= property")


def _matched(path: Path, pattern: str) -> str:
    match = re.search(pattern, path.read_text(), flags=re.MULTILINE)
    if match is None:
        raise AssertionError(f"{path.relative_to(ROOT)} has no release version")
    return match.group(1)


def test_sdk_version_1_all_release_metadata_matches_contract() -> None:
    canonical = json.loads((ROOT / "spec/nrouter-sdk-spec.json").read_text())["version"]
    with (ROOT / "sdks/python/pyproject.toml").open("rb") as handle:
        python_version = tomllib.load(handle)["project"]["version"]
    with (ROOT / "sdks/rust/Cargo.toml").open("rb") as handle:
        rust_version = tomllib.load(handle)["package"]["version"]

    pom = ET.parse(ROOT / "sdks/java/pom.xml").getroot()
    namespace = {"m": "http://maven.apache.org/POM/4.0.0"}

    versions = {
        "javascript": json.loads((ROOT / "sdks/js/package.json").read_text())[
            "version"
        ],
        "python": python_version,
        "java": pom.findtext("m:version", namespaces=namespace),
        "kotlin": _property(ROOT / "sdks/kotlin/gradle.properties", "version"),
        "android": _property(ROOT / "sdks/android/gradle.properties", "version"),
        "android dependency lock": _matched(
            ROOT / "sdks/android/gradle.lockfile",
            r"^ai\.nrouter:nrouter-sdk-kotlin:([^=]+)=",
        ),
        "go": (ROOT / "sdks/go/VERSION").read_text().strip()
        if (ROOT / "sdks/go/VERSION").exists()
        else "<missing>",
        "rust": rust_version,
        "swift": (ROOT / "sdks/swift/VERSION").read_text().strip()
        if (ROOT / "sdks/swift/VERSION").exists()
        else "<missing>",
        "dart": _matched(ROOT / "sdks/dart/pubspec.yaml", r"^version:\s*([^\s]+)$"),
        "r": _matched(ROOT / "sdks/r/DESCRIPTION", r"^Version:\s*([^\s]+)$"),
    }

    assert versions == dict.fromkeys(versions, canonical), versions


def test_sdk_version_2_go_module_path_carries_the_release_major() -> None:
    version = (ROOT / "sdks/go/VERSION").read_text().strip()
    major = int(version.split(".", 1)[0])
    module = (
        (ROOT / "sdks/go/go.mod").read_text().splitlines()[0].removeprefix("module ")
    )

    if major >= 2:
        assert module.endswith(
            f"/v{major}"
        ), f"Go {version} requires a /v{major} module path; got {module}"


def test_sdk_version_3_android_cannot_publish_ahead_of_its_kotlin_core() -> None:
    """Android declares api("ai.nrouter:nrouter-sdk-kotlin:<same version>").

    Publishing the Android artifact while that core is absent from Central ships
    a POM whose dependency no consumer can resolve, and Central never lets a
    published coordinate be replaced.  Staging it locally is not enough: the
    runner's Maven Local satisfies the BUILD and nobody else's.

    This replaces the old source-only assertion.  Android now publishes; what
    must stay true is the ORDER.
    """
    workflow = (ROOT / ".github/workflows/android-sdk-publish.yml").read_text()
    assert "nrouter-sdk-kotlin/$VERSION/nrouter-sdk-kotlin-$VERSION.pom" in workflow, (
        "android must check its Kotlin core is on Central before publishing"
    )
    assert "is not on Central yet" in workflow, "the core check must skip, not proceed"

    build = (ROOT / "sdks/android/build.gradle.kts").read_text()
    assert "useInMemoryPgpKeys" in build, "a keyring import outlives the step"
    # AGP registers the `release` publication lazily, so signing it at
    # configuration time throws; the signing block must defer.
    assert "afterEvaluate { sign(" in build


def test_sdk_version_5_kotlin_release_cannot_skip_signing_or_staging() -> None:
    """Kotlin publishes to Central, so the two irreversible mistakes get gates.

    Central assigns a coordinate permanently on release and rejects unsigned
    artifacts only after the upload has consumed the deployment name.  So the
    workflow must (a) verify a signature exists before uploading and (b) stage
    rather than auto-release.  Neither is provable by running the happy path.
    """
    workflow = (ROOT / ".github/workflows/kotlin-sdk-publish.yml").read_text()

    # Kotlin publishes automatically, like every other lane and like the Java
    # SDK's <autoPublish>true</autoPublish>. The guards that matter run BEFORE
    # the upload and are asserted below; a human release step is not a guard,
    # it is a single point of forgetting.
    assert "publishingType=AUTOMATIC" in workflow
    assert "Refuse an unsigned bundle" in workflow, "no pre-upload signature check"
    assert "Verify Central serves it" in workflow, (
        "a 201 is acceptance for validation, not publication"
    )
    # Asserting the step's NAME would pass against a step that checks nothing.
    # These two assert the mechanism that makes it non-vacuous: it counts the
    # artifacts first, so an empty staging directory fails instead of reporting
    # success after zero iterations.
    assert 'signable="$(find' in workflow, "signature check does not count artifacts"
    assert '"$signable" -lt 3' in workflow, "no floor on the artifact count"
    assert "no version= in" in workflow, "an empty version would release no coordinate"

    # A release step that runs on a pull request would leak release credentials
    # to any fork that opens one.
    assert "github.ref == 'refs/heads/main'" in workflow

    build = (ROOT / "sdks/kotlin/build.gradle.kts").read_text()
    assert "signing" in build
    assert "useInMemoryPgpKeys" in build, "a keyring import outlives the step"


def test_sdk_version_6_registry_publishes_refuse_an_ambiguous_existence_check() -> None:
    """crates.io and Central both spend a version permanently on acceptance.

    So "does this version already exist?" has three answers, not two, and the
    third — anything that is neither 200 nor 404 — must stop the run.  Treating
    an error page as "not published" is what republishes a live coordinate.
    """
    for wf in ("rust-sdk-publish", "kotlin-sdk-publish", "dart-sdk-publish"):
        workflow = (ROOT / f".github/workflows/{wf}.yml").read_text()
        assert "cannot tell whether" in workflow, f"{wf} guesses on an ambiguous status"
        assert "is not a release version" in workflow, f"{wf} accepts a junk version"
        assert "github.ref == 'refs/heads/main'" in workflow, f"{wf} may release off main"

    # Publishing must be verified at the registry: `cargo publish` exiting 0
    # means the upload was accepted, not that the index serves it.
    rust = (ROOT / ".github/workflows/rust-sdk-publish.yml").read_text()
    assert "Verify crates.io serves it" in rust
    dart = (ROOT / ".github/workflows/dart-sdk-publish.yml").read_text()
    assert "Verify pub.dev serves it" in dart


def test_sdk_version_7_tag_driven_sdks_are_tagged_by_the_release_workflow() -> None:
    """Swift and Go publish from a git tag, so the tag IS the release.

    The tag the release workflow pushes must match the pattern the publishing
    workflow triggers on, or the release ships with no lane having checked it.
    That already happened: 3.1.1 pushed `v3.1.1`, swift-sdk-publish.yml listens for
    a BARE `[0-9]+.[0-9]+.[0-9]+`, and Swift's lane never ran for that release.
    """
    tagger = (ROOT / ".github/workflows/sdk-release-tags.yml").read_text()
    swift = yaml.safe_load((ROOT / ".github/workflows/swift-sdk-publish.yml").read_text())
    go = yaml.safe_load((ROOT / ".github/workflows/go-sdk-publish.yml").read_text())

    # `on` parses as the boolean True in YAML 1.1, which is why this is d[True].
    swift_patterns = swift[True]["push"]["tags"]
    go_patterns = go[True]["push"]["tags"]

    # Swift takes a bare version; a `v` prefix matches none of its patterns.
    assert any(p.startswith("[0-9]") for p in swift_patterns), swift_patterns
    assert '"$VERSION" "sdks/go/v$VERSION"' in tagger, (
        "the tagger must push a bare version for Swift and sdks/go/v* for Go"
    )
    assert any(p.startswith("sdks/go/v") for p in go_patterns), go_patterns

    # A tag is a permanent release for these two -- proxy.golang.org caches a
    # module version forever -- so the tagger must never move one.
    assert "--force" not in tagger, "a release tag must never be moved"
    assert "git rev-parse -q --verify" in tagger, "the tagger must skip existing tags"
    assert "check_conformance.py" in tagger, "tagging must not precede the gates"


def test_sdk_version_4_publishable_sdks_carry_registry_metadata() -> None:
    """A publishable SDK must be publishable for real, not merely unblocked.

    Removing `publish = false` or `publish_to: none` is one line; a registry
    rejects the upload for a different set of reasons, and on crates.io and
    pub.dev a version number is spent the moment it is accepted.  This asserts
    the fields those two registries actually require.
    """
    with (ROOT / "sdks/rust/Cargo.toml").open("rb") as handle:
        package = tomllib.load(handle)["package"]
    assert package.get("publish") is not False, "rust is blocked from publishing"
    for field in ("description", "license", "repository", "readme"):
        assert package.get(field), f"crates.io requires package.{field}"

    pubspec = (ROOT / "sdks/dart/pubspec.yaml").read_text()
    assert not re.search(r"^publish_to:", pubspec, re.M), "dart is blocked from publishing"
    for field in ("description", "homepage", "repository"):
        assert re.search(rf"^{field}:", pubspec, re.M), f"pub.dev requires {field}"

    # pub.dev warns when the CHANGELOG omits the version being published, and a
    # published version cannot be amended afterwards.
    version = json.loads((ROOT / "spec/nrouter-sdk-spec.json").read_text())["version"]
    changelog = (ROOT / "sdks/dart/CHANGELOG.md").read_text()
    assert re.search(rf"^##\s+{re.escape(version)}\s*$", changelog, re.M), (
        f"sdks/dart/CHANGELOG.md has no '## {version}' entry"
    )


def test_publishing_doc_matches_canonical_version() -> None:
    canonical = json.loads((ROOT / "spec/nrouter-sdk-spec.json").read_text())["version"]
    publishing = (ROOT / "PUBLISHING.md").read_text()
    assert f"**`{canonical}`**" in publishing, (
        f"PUBLISHING.md does not state the canonical release version {canonical}"
    )
    assert f"git tag `sdks/go/v{canonical}`" in publishing, (
        f"PUBLISHING.md Go tag example does not match canonical release version {canonical}"
    )
    assert "3.1.2" not in publishing, "PUBLISHING.md still contains stale 3.1.2 version"


import unittest  # noqa: E402


class ReleaseVersionTests(unittest.TestCase):
    def test_all_release_metadata_matches_contract(self) -> None:
        test_sdk_version_1_all_release_metadata_matches_contract()

    def test_go_module_path_carries_the_release_major(self) -> None:
        test_sdk_version_2_go_module_path_carries_the_release_major()

    def test_android_cannot_publish_ahead_of_its_kotlin_core(self) -> None:
        test_sdk_version_3_android_cannot_publish_ahead_of_its_kotlin_core()

    def test_publishable_sdks_carry_registry_metadata(self) -> None:
        test_sdk_version_4_publishable_sdks_carry_registry_metadata()

    def test_kotlin_release_cannot_skip_signing_or_staging(self) -> None:
        test_sdk_version_5_kotlin_release_cannot_skip_signing_or_staging()

    def test_registry_publishes_refuse_an_ambiguous_existence_check(self) -> None:
        test_sdk_version_6_registry_publishes_refuse_an_ambiguous_existence_check()

    def test_tag_driven_sdks_are_tagged_by_the_release_workflow(self) -> None:
        test_sdk_version_7_tag_driven_sdks_are_tagged_by_the_release_workflow()

    def test_publishing_doc_matches_canonical_version(self) -> None:
        test_publishing_doc_matches_canonical_version()
