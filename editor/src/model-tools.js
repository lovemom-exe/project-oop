// Điểm quét và khung phòng dùng cùng hệ mét.
const byId = (id) => document.getElementById(id);

export async function configureModel(viewport, { job, layout }) {
  const scan = job.artifact_urls['scan.glb'];
  const editable = layout.objects.length > 0;
  byId('scan-tools').hidden = true;
  byId('model-title').textContent = editable ? 'Chỉnh sửa 3D' : 'Mô hình 3D';
  byId('model-intro').textContent = editable
    ? 'Chọn đồ vật để chỉnh sửa. Kéo nền để xoay góc nhìn.'
    : 'Khung phòng theo kích thước mặt bằng. Kéo để xoay góc nhìn.';
  byId('object-tools').hidden = byId('delete').hidden = !editable;
  byId('return').textContent = editable ? 'Cập nhật mặt bằng 2D' : 'Về mặt bằng 2D';
  if (!scan) return;

  const { room } = layout;
  const slice = byId('slice');
  slice.max = Math.ceil((room.height + 0.1) * 100) / 100;
  slice.value = layout.provenance.cut_height_m ?? Math.min(1.45, room.height * 0.75);
  byId('model-intro').textContent = 'Đang nạp điểm quét…';
  const count = await viewport.loadScan(scan, slice.valueAsNumber);
  byId('model-intro').textContent = count.toLocaleString('vi-VN') +
    ' điểm từ tệp PLY. Đồ đạc nằm trong bản quét, chưa được tách để chỉnh sửa.';
  byId('scan-tools').hidden = false;
  function camera(top = false) {
    viewport.frameRoom(room, top);
    byId('overhead').setAttribute('aria-pressed', String(top));
    byId('perspective').setAttribute('aria-pressed', String(!top));
  }
  function toggle(visible) {
    viewport.showScan(visible);
    camera();
    byId('slice-tools').hidden = !visible;
    byId('scan-view').setAttribute('aria-pressed', String(visible));
    byId('shell-view').setAttribute('aria-pressed', String(!visible));
  }
  byId('scan-view').onclick = () => toggle(true);
  byId('shell-view').onclick = () => toggle(false);
  byId('overhead').onclick = () => camera(true);
  byId('perspective').onclick = () => camera();
  slice.oninput = () => {
    viewport.cut.constant = slice.valueAsNumber;
    viewport.invalidate();
    byId('slice-label').value = slice.valueAsNumber.toFixed(2) + ' m';
  };
  slice.oninput();
  toggle(true);
}
