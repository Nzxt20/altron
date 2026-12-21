// 21.12 (хозяин: «для удаления пусть требует отпечатки»): подтверждение удаления только отпечатком пальца.
// altron-touchid "<причина>" ["<кнопка отмены>"]  → код 0 — отпечаток принят; 1 — отказ/отмена/время вышло; 2 — Touch ID недоступен.
// Пароль Мака не принимается: политика deviceOwnerAuthenticationWithBiometrics, кнопки «Ввести пароль» нет.
import Foundation
import LocalAuthentication

let reason = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "Альтрон хочет удалить файлы"
let ctx = LAContext()
ctx.localizedFallbackTitle = ""          // без запасного пароля
ctx.localizedCancelTitle = CommandLine.arguments.count > 2 ? CommandLine.arguments[2] : "Не удалять"   // по языку Альтрона
var err: NSError?
guard ctx.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &err) else {
    FileHandle.standardError.write(("нет Touch ID: " + (err?.localizedDescription ?? "?") + "\n").data(using: .utf8)!)
    exit(2)
}
let sem = DispatchSemaphore(value: 0)
var ok = false
var why = ""
ctx.evaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, localizedReason: reason) { success, e in
    ok = success
    why = e?.localizedDescription ?? ""
    sem.signal()
}
if sem.wait(timeout: .now() + 60) == .timedOut {
    ctx.invalidate()
    FileHandle.standardError.write("время вышло\n".data(using: .utf8)!)
    exit(1)
}
if !ok { FileHandle.standardError.write((why + "\n").data(using: .utf8)!) }
exit(ok ? 0 : 1)
