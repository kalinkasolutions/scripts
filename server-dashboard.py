#!/usr/bin/env python3
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor

CPU_WARN = 60
DISK_WARN = 45
GPU_WARN = 70

RED = "\033[1;31m"
GREEN = "\033[1;32m"
RESET = "\033[0m"

SEP = "+-----------------------+-------------------------+"


def color(val, warn):
    return RED if float(val) >= warn else GREEN


def cell(value):
    return f"{value:<23}"


def row(label, temp, warn):
    clr = color(temp, warn)
    return f"| {label:<21} | {clr}{temp:<21}°C{RESET} |"


def cpu_temps():
    model = subprocess.check_output(
        ["awk", "-F:", "/^model name/{print $2; exit}", "/proc/cpuinfo"], text=True
    ).strip()
    data = json.loads(
        subprocess.check_output(["sensors", "-j"], stderr=subprocess.DEVNULL)
    )
    out = [
        SEP,
        f"| {'CPU: ' + model:<47} |",
        SEP,
    ]
    for chip in data.values():
        for key, feature in chip.items():
            if not key.startswith("Core "):
                continue
            temp = next(v for k, v in feature.items() if k.endswith("_input"))
            out.append(row(f"{key}:", f"+{temp:.1f}", CPU_WARN))
    out.append(SEP)
    return out


def disk_temps():
    out = [
        SEP,
        f"| {'Disk Drive':<21} | {'Temperature':<23} |",
        SEP,
    ]
    for letter in "abcde":
        dev = f"/dev/sd{letter}"
        try:
            data = json.loads(
                subprocess.check_output(
                    ["smartctl", "-j", "-a", dev], stderr=subprocess.DEVNULL
                )
            )
            temp = data.get("temperature", {}).get("current")
            if temp is None:
                out.append(f"| {dev:<21} | {cell('SLEEPING/NA')} |")
            else:
                out.append(row(dev, str(temp), DISK_WARN))
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue
    out.append(SEP)
    return out


def gpu_temps():
    out = []
    result = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=name,temperature.gpu,power.draw,power.limit,memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return out
    for line in result.stdout.strip().splitlines():
        name, temp, pwr_draw, pwr_lim, mem_used, mem_total = [
            x.strip() for x in line.split(",")
        ]
        temp = int(temp)
        vram = f"{int(mem_used) / 1024:.1f} / {int(mem_total) / 1024:.1f} GiB"
        power = f"{pwr_draw}W / {pwr_lim}W"
        clr = color(temp, GPU_WARN)
        out += [
            SEP,
            f"| {name:<47} |",
            SEP,
            f"| {'Temperature':<21} | {clr}{temp:<21}°C{RESET} |",
            f"| {'Power Usage':<21} | {cell(power)} |",
            f"| {'VRAM Usage':<21} | {cell(vram)} |",
            SEP,
        ]
    return out


with ThreadPoolExecutor() as executor:
    f_cpu = executor.submit(cpu_temps)
    f_disk = executor.submit(disk_temps)
    f_gpu = executor.submit(gpu_temps)

print("\n".join(f_cpu.result() + f_disk.result() + f_gpu.result()))
