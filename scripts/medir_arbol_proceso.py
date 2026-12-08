import json, os, pathlib, subprocess, sys, time

cmd = sys.argv[1:]
tmp_root = pathlib.Path(os.environ['TMPDIR'])
clk = os.sysconf(os.sysconf_names['SC_CLK_TCK'])
proc_root = pathlib.Path('/proc')
start = time.perf_counter()
p = subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
pgrp = p.pid
last_ticks = {}
cpu_ticks = 0
peak_pss_kib = peak_rss_kib = peak_tmp_bytes = 0
samples = 0
while p.poll() is None:
    rss = pss = 0
    for item in proc_root.iterdir():
        if not item.name.isdigit():
            continue
        try:
            stat = (item / 'stat').read_text()
            tail = stat[stat.rfind(')') + 2:].split()
            if int(tail[2]) != pgrp:
                continue
            pid = int(item.name)
            ticks = int(tail[11]) + int(tail[12])
            prior = last_ticks.get(pid, ticks)
            cpu_ticks += max(0, ticks - prior)
            last_ticks[pid] = ticks
            status = (item / 'status').read_text().splitlines()
            rss_line = next((x for x in status if x.startswith('VmRSS:')), None)
            if rss_line: rss += int(rss_line.split()[1])
            rollup = (item / 'smaps_rollup').read_text().splitlines()
            pss_line = next((x for x in rollup if x.startswith('Pss:')), None)
            if pss_line: pss += int(pss_line.split()[1])
        except (FileNotFoundError, PermissionError, ProcessLookupError, ValueError, StopIteration):
            continue
    peak_rss_kib = max(peak_rss_kib, rss)
    peak_pss_kib = max(peak_pss_kib, pss)
    total = 0
    for root, _, files in os.walk(tmp_root):
        for name in files:
            try: total += (pathlib.Path(root) / name).stat().st_size
            except FileNotFoundError: pass
    peak_tmp_bytes = max(peak_tmp_bytes, total)
    samples += 1
    time.sleep(0.02)
out, err = p.communicate()
wall = time.perf_counter() - start
print(json.dumps({
    'command': cmd, 'exit_code': p.returncode, 'wall_seconds': wall,
    'process_group_cpu_ticks_sampled': cpu_ticks, 'clock_ticks_per_second': clk,
    'process_group_cpu_seconds_sampled': cpu_ticks / clk,
    'process_group_pss_peak_kib_sampled': peak_pss_kib,
    'process_group_rss_peak_kib_sampled': peak_rss_kib,
    'tmp_peak_bytes_sampled': peak_tmp_bytes, 'samples': samples, 'interval_seconds': .02,
    'sampling_method': '/proc process group stat utime/stime, smaps_rollup PSS and VmRSS; TMPDIR file sizes',
    'stdout': out, 'stderr': err
}, ensure_ascii=False))
sys.exit(p.returncode)
