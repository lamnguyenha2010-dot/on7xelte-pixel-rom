# NovaOS 11 — Custom ROM Mới Hoàn Toàn cho Samsung Galaxy J7 Prime (`SM-G610F` / `on7xelte`)

Dự án build mới hoàn toàn một bản Custom ROM riêng mang tên **NovaOS 11** trên nhánh `novaos-a11`, biên dịch trực tiếp từ mã nguồn **LineageOS 18.1 đồng bộ mới nhất (Android 11, vá bảo mật tới cuối 2026)** kết hợp Device / Vendor / Kernel 3.18 của `DevOtag-Open-Source` và hệ thống tinh chỉnh riêng cho phần cứng **Exynos 7870 (3 GB RAM)**.

---

## Điểm mới của NovaOS 11

- **Nền Android 11 đồng bộ 100% (`LineageOS 18.1`)**: bản vá bảo mật mới nhất, siêu nhẹ RAM, giữ userspace 32-bit `arm` + kernel 64-bit `arm64` và nằm gọn trong phân vùng gốc **3.0 GB `/system`** (không cần chia lại `VENDOR`).
- **Branding & Kernel riêng (`customize_rom.py`)**:
  - Tự đặt tên ROM (`NovaOS`), phiên bản (`v1.0`), maintainer qua `vendor/lineage/config/common.mk` và `vendor/extra/product.mk` (`ro.novaos.*`).
  - Biên dịch lại **Kernel Exynos 7870 3.18** bằng GCC 4.9 với tag `NovaKernel-7870`, đặt mặc định I/O scheduler **`noop`** ngay từ `defconfig` và bật **`CONFIG_BPF_JIT=y`**.
- **Tối ưu mượt & tiết kiệm RAM cho 3 GB RAM**:
  1. Bật **ZRAM 1.5 GB nén LZ4** (`swappiness=100`, `page-cluster=0`, `vfs_cache_pressure=80`).
  2. Tinh chỉnh **Interactive Governor** (`hispeed_freq=1144000`, `go_hispeed_load=70`, `boostpulse_duration=40000`).
  3. Tối ưu **eMMC Flash** (`scheduler=noop`, `read_ahead_kb=128`, tắt `iostats` & `add_random`).
  4. Tắt **GPU background blur** (`TARGET_DISABLE_BLUR := true`), bật `debug.sf.latch_unsignaled=1`, `persist.sys.ui.hw=true`, và tinh chỉnh **LMKD** (`ro.lmk.kill_heaviest_task=true`).
  5. Tích hợp sẵn **MindTheGapps 32-bit (`rho`)**, gỡ app thừa (`Email`, `Exchange2`, `Backgrounds`, `Eleven`, `Etar`, `Jelly`, `Seedvault`, `crDroidMusic`, `MatLog`), bật cử chỉ Pixel, icon tròn và animation `0.75x`.
  6. Hardening `ro.adb.secure=1` cho sử dụng hằng ngày.

---

## Khắc phục triệt để lỗi sập Runner (OOM) từ bản build cũ

Lần build LineageOS 18.1 trước trên nhánh `main` (`run 48959042981`) bị GitHub Actions ngắt sau ~3.5 giờ (*"The hosted runner lost communication with the server"*) do 4 tiến trình Java/Soong cùng chạy `-j4` với `-Xmx6g` trên runner 16 GB RAM + 4 GB swap gây tràn bộ nhớ (OOM killer đá văng tiến trình runner).

Workflow mới [build-novaos.yml](.github/workflows/build-novaos.yml) khắc phục bằng 6 lớp bảo vệ:
1. Bảo vệ tiến trình `Runner.Listener` và `Runner.Worker` khỏi Linux OOM killer (`oom_score_adj = -900`).
2. Sử dụng trực tiếp ổ đĩa `ext4` gốc trên runner 146 GB (không tạo loopback làm nghẹt `/`) kèm **Swap 8 GB**.
3. Giới hạn JVM heap **`_JAVA_OPTIONS="-Xmx4g"`**, tắt `ccache`/`ThinLTO` và compile **`m -j4 bacon`** (tận dụng đủ 4 vCPU, hoàn tất trong ~3.5–4.2 giờ).
4. Mặc định **`dexpreopt_mode: boot_and_system_server`** (chỉ preopt boot image & `system_server`, vừa giảm mạnh RAM/ổ cứng lúc build vừa giữ máy boot nhanh).
5. Bỏ tải prebuilt macOS/MIPS ngay lúc `repo init -g default,-darwin,-mips,-notdefault` và dọn sạch `.repo`, `.git`, prebuilts không dùng trước khi build.
6. Có **watchdog log** in dung lượng đĩa & RAM/Swap mỗi 5 phút để theo dõi trực tiếp.

---

## Bước 1: Kiểm tra & Bấm Build trên GitHub Actions

1. Mở repo trên GitHub → tab **Actions**.
2. Kiểm tra workflow **Validate NovaOS Config** chạy tự động trên nhánh `novaos-a11` báo xanh (unit test + `git ls-remote` toàn bộ upstream + dry-run 2x trên upstream thật).
3. Chọn một trong hai cách để kích hoạt build:
   - **Cách A (khuyên dùng từ CLI/Git)**: đẩy một tag dạng `build-novaos-*` từ nhánh `novaos-a11`:
     ```powershell
     git tag build-novaos-v1.0-1
     git push origin build-novaos-v1.0-1
     ```
   - **Cách B (từ giao diện GitHub)**: vào workflow **Build NovaOS 11 ROM (SM-G610F)** → bấm **Run workflow** → chọn **Use workflow from: `novaos-a11`** (có thể tùy chỉnh `rom_name`, `rom_version`, `kernel_tag`, `include_gapps`, `debloat`, `build_variant`, `dexpreopt_mode`).
4. Sau khi build xong (~3.5 – 5 giờ), vào mục **Releases** để tải:
   - `NovaOS-11.0-*-on7xelte-v1.0.zip`
   - `NovaOS-11.0-*-on7xelte-v1.0.zip.sha256sum`
   - `build_info.txt`

---

## Bước 2: Flash lên `SM-G610F` & Kiểm tra sau khi boot

1. **Giữ an toàn IMEI/EFS**: thư mục `backups/` đã có sẵn bản backup `efs.img`, `cpefs.img`, `boot.img` (nếu cần backup lại, chạy `.\scripts\backup_efs_and_boot.ps1`).
2. Cắm điện thoại đang ở **TWRP** vào PC và đẩy ROM vào máy:
   ```powershell
   .\scripts\flash_rom.ps1 -RomZip "C:\Users\<TenBan>\Downloads\NovaOS-11.0-xxxxxxxx-on7xelte-v1.0.zip"
   ```
3. Trong TWRP: **Wipe** (`Dalvik / ART Cache`, `System`, `Data`, `Cache`) → **Install** file `.zip` → **Reboot System** (lần đầu boot ~3–5 phút).
4. Sau khi vào Android 11, bật **USB Debugging** và chạy kiểm tra toàn bộ thông số NovaOS:
   ```powershell
   .\scripts\verify_device.ps1
   ```
