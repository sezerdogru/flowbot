// AŞAMA: project — projeyi bul/oluştur (mantık projectlib.js içinde).
async function stageMain(task) {
  if (!task || !task.project_name) {
    const error = "Proje görevi veya adı yok.";
    WARN(error);
    return { ok: false, error };
  }
  const ok = await ensureProject(task.project_name);
  return ok
    ? { ok: true }
    : { ok: false, error: `Hedef proje bulunamadı veya oluşturulamadı: ${task.project_name}` };
}
