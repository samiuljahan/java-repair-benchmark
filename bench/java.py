"""Java 21 scoring with the same restricted macOS subprocesses as the original run."""

import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

if sys.platform == "darwin":
    import resource
from .data import CACHE, PACKAGE, fetch

JARS = {
    "junit/junit/4.13.2/junit-4.13.2.jar": "8e495b634469d64fb8acfa3495a065cbacc8a0fff55ce1e31007be4c16dc57d3",
    "org/hamcrest/hamcrest-core/1.3/hamcrest-core-1.3.jar": "66fdef91e9739348df7a096aa384a5685f4e875584cce89386a7a47251c4d8e9",
}
BIND = {
    "javax/xml/bind/jaxb-api/2.3.1/jaxb-api-2.3.1.jar": "88b955a0df57880a26a74708bc34f74dcaf8ebf4e78843a28b50eae945732b06"
}
JS = {
    "org/openjdk/nashorn/nashorn-core/15.4/nashorn-core-15.4.jar": "6f816e84dfd63a81d4eaa7829c08337bbaff3ec683ff3bf6bbd90d017a00dc6f",
    "org/ow2/asm/asm-analysis/7.3.1/asm-analysis-7.3.1.jar": "46b8a8efd4b94facb5ab4b35afe30ee0546ae7a43d2c64e6def56c2f168fefa5",
    "org/ow2/asm/asm-commons/7.3.1/asm-commons-7.3.1.jar": "87cd8bb3c6bf6bcbb33fca48060c5065f66ebf6a3d7de9bf18bff51bcf156ebc",
    "org/ow2/asm/asm-tree/7.3.1/asm-tree-7.3.1.jar": "f91a4a8aa868c5c4665bb4fd134019a91f9f8b9216527fba295e3c8b5422b78b",
    "org/ow2/asm/asm-util/7.3.1/asm-util-7.3.1.jar": "182128592742ed4883ac82bf205f137b6bfbe1234c68e6feb13759e75a85b729",
    "org/ow2/asm/asm/7.3.1/asm-7.3.1.jar": "2f67e11ceec819ebd88ddee5300aba699b1cbab2e20c22e97cf027d3be93959b",
}
# These exact responses contain an unused Method import or an uncalled
# main using standard input/output. They still run with the same OS sandbox.
REVIEWED = frozenset(
    {
        "4ea2ccdf0ffdc1609a0dad8405feaa40cb774ec241766efe39a2b23649d1c5c8",
        "5fe73c9f368066dbc0a0cc5feb80268e4e2fe15d058245dfad894804ec19e4fc",
    }
)


def jdk():
    if sys.platform != "darwin" or not Path("/usr/bin/sandbox-exec").is_file():
        raise RuntimeError(
            "Scoring requires macOS with sandbox-exec. Use the offline report elsewhere."
        )
    home = os.environ.get("JAVA_HOME")
    if not home:
        raise RuntimeError("Set JAVA_HOME to a JDK 21 installation.")
    path = Path(home).resolve()
    if not re.search(
        r'^JAVA_VERSION="21(?:[."]|$)', (path / "release").read_text(), re.M
    ):
        raise ValueError("Expected JDK 21")
    return path


def jars(name):
    return {**JARS, **{"string_to_md5": BIND, "do_algebra": JS}.get(name, {})}


def jar_file(rel, expected, download=False):
    existing = Path.home() / ".m2" / "repository" / rel
    if (
        existing.is_file()
        and hashlib.sha256(existing.read_bytes()).hexdigest() == expected
    ):
        return existing
    return fetch(
        "https://repo.maven.apache.org/maven2/" + rel,
        CACHE / "jars" / rel,
        expected,
        download,
    )


def limits():
    resource.setrlimit(resource.RLIMIT_CPU, (22, 25))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 * 1024**2, 8 * 1024**2))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def invoke(work, tool, args):
    JDK = jdk()
    binary = str(JDK / "bin" / tool)
    cmd = [
        "/usr/bin/sandbox-exec",
        "-D",
        "JOB=" + str(work),
        "-D",
        "JAVA_HOME=" + str(JDK),
        "-D",
        "JAVA_BIN=" + binary,
        "-f",
        str(PACKAGE / "java.sb"),
        binary,
    ]
    options = [
        "-XX:-UsePerfData",
        "-XX:ActiveProcessorCount=2",
        "-Xmx384m",
        "-Djava.io.tmpdir=" + str(work),
        "-Duser.home=" + str(work),
    ]
    cmd.extend([("-J" if tool == "javac" else "") + o for o in options])
    env = {
        "HOME": str(work),
        "TMPDIR": str(work),
        "LANG": "en_US.UTF-8",
        "PATH": "/usr/bin:/bin",
        "JAVA_HOME": str(JDK),
    }
    with tempfile.TemporaryFile(dir="/private/tmp") as fp:
        try:
            result = subprocess.run(
                cmd + args,
                cwd=work,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=fp,
                stderr=subprocess.STDOUT,
                timeout=30,
                preexec_fn=limits,
            )
        except subprocess.TimeoutExpired:
            return 124, "Timeout"
        fp.seek(0)
        out = fp.read(8192).decode("utf8", "replace")
        fp.seek(max(0, os.fstat(fp.fileno()).st_size - 512))
        end = fp.read(512).decode("utf8", "replace")
        return result.returncode, (out if out.endswith(end) else out + " ... " + end)


def extract(text):
    blocks = re.findall(r"```(?:java)?[ \t]*\r?\n(.*?)```", text, re.I | re.S)
    return (blocks[0] if len(blocks) == 1 else text).strip()


def evaluate(r, src):
    name = r["task_id"].upper()
    test = "TEST_" + name
    count = r["unit_tests"].count("@org.junit.Test")
    if not count or not re.fullmatch("[A-Z_0-9]+", name):
        raise ValueError(name)
    if not re.search(r"\bpackage\s+humaneval\.buggy\s*;", src) or not re.search(
        r"public\s+class\s+" + name + r"\b", src
    ):
        return {"status": "invalid_source"}
    if re.search(
        r"\b(?:Runtime|ProcessBuilder|System(?!\.arraycopy\()|Thread|ClassLoader|Unsafe|junit)\b|java\.(?:io|net|nio|lang\.reflect)|\\u[\da-fA-F]{4}",
        src,
    ):
        if hashlib.sha256(src.encode()).hexdigest() not in REVIEWED:
            return {"status": "needs_review"}
    with tempfile.TemporaryDirectory(dir="/private/tmp", prefix="local-java-") as job:
        work = Path(job).resolve()
        cp = ["."]
        for rel, expected in jars(r["task_id"]).items():
            jar = jar_file(rel, expected)
            shutil.copyfile(jar, work / jar.name)
            cp.append(jar.name)
        cp = ":".join(cp)
        (work / (name + ".java")).write_text(src)
        (work / (test + ".java")).write_text(r["unit_tests"])
        rc, log = invoke(
            work,
            "javac",
            [
                "-proc:none",
                "--release",
                "21",
                "-encoding",
                "UTF-8",
                "-cp",
                cp,
                "-d",
                ".",
                name + ".java",
                test + ".java",
            ],
        )
        if rc:
            if "error:" not in log:
                raise RuntimeError(log[:750])
            return {"status": "compile_error", "log": log[:500]}
        rc, log = invoke(
            work, "java", ["-cp", cp, "org.junit.runner.JUnitCore", "humaneval." + test]
        )
        if rc == 0 and re.search(r"OK \(" + str(count) + r" tests?\)\s*$", log):
            return dict(status="pass", tests=count)
        failed = re.search(r"Tests run: (\d+),\s+Failures: (\d+)", log)
        if rc == 1 and failed and int(failed[1]) == count and int(failed[2]) > 0:
            return dict(
                status="fail",
                tests=count,
                failures=int(failed[2]),
                log=log[log.find("There ") :][:480] if "There " in log else log[-420:],
            )
        if rc in (124, -signal.SIGXCPU):
            return dict(status="timeout", limit="CPU" if rc < 0 else "wall")
        raise RuntimeError((name, rc, log[:500], log[-280:]))
