echo "== version"; rpm -q oliba-desktop connorai; cat /etc/os-release | head -2; uname -r
echo "== fallos"; systemctl --failed --no-legend; systemctl is-system-running; getenforce
echo "== discos"; findmnt --real -o TARGET,SOURCE,FSTYPE; lsblk -o NAME,SIZE,FSTYPE,LABEL
echo "== cuenta"; id prueba; ls /home; getent passwd liveuser; hostname; localectl | head -4; timedatectl | grep -i "zone\|RTC in"
echo "== etiquetas"; find / -xdev -context '*unlabeled_t*' 2>/dev/null | head -3
echo "== arranque"; [ -d /sys/firmware/efi ] && efibootmgr | head -6 || echo BIOS; mokutil --sb-state 2>&1 | head -1; cat /proc/cmdline
echo "== servicios"; for s in thermald power-profiles-daemon bluetooth firewalld chronyd cups.path NetworkManager fwupd passim sshd systemd-homed; do echo -n "$s $(systemctl is-active $s) · "; done; echo; powerprofilesctl get 2>&1
echo "== memoria"; cat /proc/sys/vm/min_free_kbytes; free -m | head -2; uptime
echo "== red"; ip -br a; getent hosts fedoraproject.org | head -1; rpm -q livesys-scripts dracut-live 2>&1 | head -2; coredumpctl list 2>&1 | tail -1
