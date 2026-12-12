# Custom ROM Thuần Google Pixel Siêu Mượt cho Samsung Galaxy J7 Prime (`SM-G610F` / `on7xelte`)

Dự án xây dựng tự động bằng **GitHub Actions (0đ)** cho **SM-G610F**:
- **Nền ROM**: LineageOS 18.1 (**Android 11**) + Device/Vendor/Kernel 3.18 của `DevOtag-Open-Source` (`eleven`).
- **Kiến trúc tối ưu RAM**: Userspace 32-bit `arm` + kernel 64-bit `arm64`, dùng **nguyên phân vùng gốc 3.0 GB `/system`** (không cần chia lại `VENDOR`, an toàn tuyệt đối).
- **Thuần Google Pixel nhẹ nhất**: Tích hợp sẵn **MindTheGapps 32-bit (`rho`)**, gỡ sạch app Lineage thừa (`Email`, `Eleven`, `Jelly`, `Etar`, `Seedvault`, `AudioFX`, `Backgrounds`), bật mặc định điều hướng cử chỉ, icon tròn Pixel, animation `0.75x`.
- **5 tối ưu mượt cho Exynos 7870 (3 GB RAM)**:
  1. Bật **ZRAM 1.5 GB nén LZ4** (`swappiness=100`, `page-cluster=0`).
  2. Tinh chỉnh **Interactive Governor** (`hispeed_freq=1144000`, `go_hispeed_load=70`, `boostpulse_duration=40000`).
  3. Tối ưu **eMMC Flash** (`scheduler=noop`, `read_ahead_kb=128`, tắt `iostats`).
  4. Tối ưu **SurfaceFlinger & LMKD** (tắt blur, `latch_unsignaled=1`, `lmk.kill_heaviest_task=true`).
  5. Hardening `ro.adb.secure=1` cho nhu cầu dùng hằng ngày.

---

## Bước 1: Đưa thư mục `d:\rom` lên GitHub (**BẮT BUỘC chọn Public repo**)

> **Quan trọng**: Phải tạo repo ở chế độ **Public** để GitHub Actions cấp runner **4 vCPU + 16 GB RAM** và **miễn phí không giới hạn phút chạy** (repo Private chỉ có 2 vCPU / 8 GB RAM và sẽ hết quota/OOM).

1. Tạo một repository mới (trống, **Public**) trên GitHub, ví dụ `https://github.com/<ten-cua-ban>/on7xelte-pixel-rom`.
2. Trên PowerShell tại `d:\rom`:
   ```powershell
   cd d:\rom
   git remote add origin https://github.com/<ten-cua-ban>/on7xelte-pixel-rom.git
   git push -u origin main
   ```

---

## Bước 2: Chạy Build ROM trên GitHub Actions

1. Mở repo trên GitHub → vào tab **Actions**.
2. Kiểm tra workflow **Validate ROM Config** tự chạy trong ~1 phút báo xanh (xác nhận toàn bộ link upstream & patch khớp 100%).
3. Chọn workflow **Build Pure-Pixel Android 11 ROM (SM-G610F)** → bấm **Run workflow**:
   - Giữ nguyên mặc định (`include_gapps: true`, `debloat_lineage: true`, `build_variant: userdebug`, `skip_dexpreopt: false`).
4. Chờ khoảng **3.5 – 5 giờ**. Khi hoàn tất, vào mục **Releases** ở bên phải trang chủ repo để tải:
   - `lineage-18.1-*-on7xelte.zip`
   - `lineage-18.1-*-on7xelte.zip.sha256sum`

*(Mẹo: nếu không may runner báo hết ổ cứng hoặc chạm mốc 6 tiếng, chạy lại workflow với tùy chọn `skip_dexpreopt: true`.)*

---

## Bước 3: Backup EFS & Flash vào `SM-G610F`

1. Cắm điện thoại đang ở **TWRP 3.6.2** vào máy tính, mở PowerShell tại `d:\rom`:
   ```powershell
   # 1. BẮT BUỘC: Backup EFS/IMEI và Boot trước khi làm bất kỳ thao tác xóa nào
   .\scripts\backup_efs_and_boot.ps1

   # 2. Kiểm tra checksum và đẩy ROM sang /sdcard/
   .\scripts\flash_rom.ps1 -RomZip "C:\Users\<TenBan>\Downloads\lineage-18.1-xxxxxxxx-UNOFFICIAL-on7xelte.zip"
   ```
2. Làm theo hướng dẫn Wipe (`Dalvik/ART Cache`, `System`, `Data`, `Cache`) & Install trên màn hình TWRP.
3. Khi máy boot vào Android 11, đăng nhập Google và cài thêm những app Google thuần bạn cần từ Play Store (ví dụ **Gboard**, **Google Phone**, **Google Messages**, **Clock**, **Lawnchair / Pixel Launcher**).
4. Bật **USB Debugging** trong Developer Options rồi chạy kiểm tra toàn bộ thông số mượt:
   ```powershell
   .\scripts\verify_device.ps1
   ```
