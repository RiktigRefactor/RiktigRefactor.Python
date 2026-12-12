// Tells the caller, on stderr, when npm has a newer version of this tool.
// Shared by the npm launchers of every RiktigRefactor tool; keep the copies the same.
"use strict";
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");

const oneDayInMilliseconds = 24 * 60 * 60 * 1000;

function isCheckWanted(installedVersion, environment) {
    if (environment.CI || environment.NO_UPDATE_NOTIFIER || environment.RIKTIG_NO_UPDATE_CHECK) return false;
    return installedVersion !== "0.0.0";
}

function parseVersion(text) {
    const match = /^(\d+)\.(\d+)\.(\d+)(?:-main\.(\d+))?$/.exec(text || "");
    if (!match) return undefined;
    const [major, minor, patch] = [match[1], match[2], match[3]].map(Number);
    if (match[4] === undefined) return { major, minor, patch, isPrerelease: false, prereleaseNumber: 0 };
    return { major, minor, patch, isPrerelease: true, prereleaseNumber: Number(match[4]) };
}

function isNewer(candidateText, installedText) {
    const candidate = parseVersion(candidateText);
    const installed = parseVersion(installedText);
    if (!candidate || !installed) return false;
    for (const part of ["major", "minor", "patch"]) {
        if (candidate[part] !== installed[part]) return candidate[part] > installed[part];
    }
    if (candidate.isPrerelease !== installed.isPrerelease) return installed.isPrerelease;
    return candidate.prereleaseNumber > installed.prereleaseNumber;
}

function newerVersion(installedVersion, distTags) {
    const tagsToCompare = ["latest"];
    if (parseVersion(installedVersion)?.isPrerelease) tagsToCompare.push("next");
    let newest;
    for (const tag of tagsToCompare) {
        const version = distTags[tag];
        if (!isNewer(version, installedVersion)) continue;
        if (newest && !isNewer(version, newest.version)) continue;
        newest = { tag, version };
    }
    return newest;
}

function cacheFile(packageName, environment) {
    let cacheDirectory = path.join(os.homedir(), ".cache");
    if (environment.XDG_CACHE_HOME) cacheDirectory = environment.XDG_CACHE_HOME;
    else if (process.platform === "win32" && environment.LOCALAPPDATA) cacheDirectory = environment.LOCALAPPDATA;
    return path.join(cacheDirectory, "riktigrefactor", `${packageName}-dist-tags.json`);
}

function readCache(file) {
    try {
        return JSON.parse(fs.readFileSync(file, "utf8"));
    } catch {
        return undefined;
    }
}

function writeCache(file, distTags, now) {
    try {
        fs.mkdirSync(path.dirname(file), { recursive: true });
        fs.writeFileSync(file, JSON.stringify({ checkedAt: now, distTags }));
    } catch {
        // A cache that cannot be written only means asking again next time.
    }
}

async function fetchDistTags(packageName, environment, signal) {
    const registry = (environment.npm_config_registry || "https://registry.npmjs.org/").replace(/\/?$/, "/");
    const response = await fetch(`${registry}-/package/${packageName}/dist-tags`, { signal });
    if (!response.ok) throw new Error(`registry answered ${response.status}`);
    const distTags = await response.json();
    if (typeof distTags !== "object" || distTags === null) throw new Error("registry answered no dist-tags");
    return distTags;
}

// Call before running the tool; call the function it returns after the tool exits.
function startCheckingForNewerVersion(packageName, installedVersion, environment = process.env) {
    if (!isCheckWanted(installedVersion, environment)) return () => {};
    const file = cacheFile(packageName, environment);
    const cached = readCache(file);
    let distTags = cached?.distTags;
    const controller = new AbortController();
    const isCacheFresh = cached && Date.now() - cached.checkedAt < oneDayInMilliseconds;
    if (!isCacheFresh) {
        fetchDistTags(packageName, environment, controller.signal).then(
            (fetched) => {
                distTags = fetched;
                writeCache(file, fetched, Date.now());
            },
            () => {},
        );
    }
    return function tellAboutNewerVersion() {
        controller.abort();
        if (!distTags) return;
        const newer = newerVersion(installedVersion, distTags);
        if (!newer) return;
        process.stderr.write(
            `${packageName} ${newer.version} is available; this is ${installedVersion}. ` +
                `Update with: npm install --global ${packageName}@${newer.tag}\n`,
        );
    };
}

module.exports = { startCheckingForNewerVersion, newerVersion };
