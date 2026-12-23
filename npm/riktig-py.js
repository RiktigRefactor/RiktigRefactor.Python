#!/usr/bin/env node
// Runs riktig-py with a Python 3.6 or later found on this machine.
"use strict";
const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { startCheckingForNewerVersion } = require("./newer-version.js");
const { version } = require("../package.json");

const sourceDirectory = path.join(__dirname, "..", "src");
// Made by older_python.py, which npm runs before it packs the package.
const sourceDirectoryForOlderPython = path.join(__dirname, "..", "older-python");
const minimumPythonVersion = [3, 6, 0];
const firstVersionThatRunsTheSource = [3, 7, 0];
const exitError = 2;

function pythonCommandsToTry() {
    if (process.env.RIKTIG_PYTHON) return [[process.env.RIKTIG_PYTHON]];
    const commands = [];
    if (process.env.VIRTUAL_ENV) {
        const pythonInVirtualEnvironment =
            process.platform === "win32"
                ? path.join(process.env.VIRTUAL_ENV, "Scripts", "python.exe")
                : path.join(process.env.VIRTUAL_ENV, "bin", "python");
        commands.push([pythonInVirtualEnvironment]);
    }
    if (process.platform === "win32") commands.push(["py", "-3"]);
    commands.push(["python3"], ["python"]);
    return commands;
}

function versionOf([program, ...programArguments]) {
    const result = spawnSync(
        program,
        [...programArguments, "-c", "import sys; print(*sys.version_info[:3])"],
        { encoding: "utf8" },
    );
    if (result.status !== 0) return undefined;
    const match = /^(\d+) (\d+) (\d+)\s*$/.exec(result.stdout);
    if (!match) return undefined;
    return match.slice(1).map(Number);
}

function isAtLeast(version, minimum) {
    const firstDifference = version.findIndex((part, index) => part !== minimum[index]);
    return firstDifference === -1 || version[firstDifference] > minimum[firstDifference];
}

function findPython() {
    const tried = [];
    for (const command of pythonCommandsToTry()) {
        const version = versionOf(command);
        if (version && isAtLeast(version, minimumPythonVersion)) return { command, version };
        let found = "not found";
        if (version) found = `Python ${version.join(".")}`;
        tried.push(`  ${command.join(" ")}: ${found}`);
    }
    return { tried };
}

function runTool(program, toolArguments) {
    return new Promise((resolve) => {
        const child = spawn(program, toolArguments, { stdio: "inherit" });
        child.on("error", (error) => resolve({ error }));
        child.on("close", (status) => resolve({ status }));
    });
}

async function main(argumentsForTool) {
    if (argumentsForTool[0] === "skill") {
        process.stdout.write(fs.readFileSync(path.join(sourceDirectory, "riktigrefactor", "SKILL.md"), "utf8"));
        return 0;
    }
    const python = findPython();
    if (!python.command) {
        process.stderr.write(
            `riktig-py needs Python ${minimumPythonVersion.slice(0, 2).join(".")} or later, and found none:\n` +
                `${python.tried.join("\n")}\n` +
                "Install it from https://www.python.org/downloads/, or set RIKTIG_PYTHON to its path.\n",
        );
        return exitError;
    }
    const [program, ...programArguments] = python.command;
    const startTool =
        "import sys; sys.path.insert(0, sys.argv[1]); from riktigrefactor.cli import main; sys.exit(main(sys.argv[2:]))";
    const tellAboutNewerVersion = startCheckingForNewerVersion("riktig-py", version);
    const result = await runTool(program, [
        ...programArguments,
        "-I",
        "-c",
        startTool,
        isAtLeast(python.version, firstVersionThatRunsTheSource) ? sourceDirectory : sourceDirectoryForOlderPython,
        ...argumentsForTool,
    ]);
    tellAboutNewerVersion();
    if (result.error) {
        process.stderr.write(`riktig-py could not run ${program}: ${result.error.message}\n`);
        return exitError;
    }
    if (result.status === null) return exitError;
    return result.status;
}

main(process.argv.slice(2)).then((exitCode) => {
    process.exitCode = exitCode;
});
