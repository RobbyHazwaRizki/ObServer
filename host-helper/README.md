# ObServer Host Helper

Skrip host ringan agar container ObServer **tidak** memerlukan akses langsung ke `/dev/sd*` atau `/dev/nvme*`.

## Instalasi di Host (Debian/Ubuntu)

```bash
sudo mkdir -p /usr/local/lib/observer-helper /var/lib/observer-helper
sudo cp smart-report.sh boot-report.sh /usr/local/lib/observer-helper/
sudo chmod +x /usr/local/lib/observer-helper/*.sh
sudo cp observer-helper.service observer-helper.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now observer-helper.service observer-helper.timer
```
