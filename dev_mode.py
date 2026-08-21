# -*- coding: utf-8 -*-
"""
Включение режима разработчика на iPhone с компьютера.

Запускается из «Режим разработчика.bat». Всё делается через службу AMFI по
обычному каналу lockdown: ни туннель, ни образ разработчика не нужны, поэтому
работает за секунду.

Два пути:

* Показать пункт в настройках (мгновенно, без перезагрузки, работает всегда).
  iOS прячет переключатель, пока телефон не получит этот запрос, — одного
  кабеля недостаточно.
* Включить целиком (телефон перезагрузится). iOS запрещает это, если на
  устройстве стоит пароль, — а он стоит почти у всех, поэтому основной путь
  всё-таки первый.
"""

from __future__ import annotations

import asyncio
import sys
import warnings

warnings.filterwarnings("ignore")


def say(text: str = "") -> None:
    print(text, flush=True)


def title(text: str) -> None:
    say()
    say(text)
    say("─" * max(len(text), 30))


async def find_phone(api: dict):
    """Находит телефон и открывает соединение. Возвращает (lockdown, описание)."""
    exc = api["exc"]

    try:
        devices = [d for d in await api["list_devices"]() if d.is_usb]
    except exc.ConnectionFailedToUsbmuxdError:
        raise SystemExit(
            "Windows не видит службу Apple.\n"
            "Установите приложение «Apple Devices» из Microsoft Store (или iTunes)."
        )

    if not devices:
        raise SystemExit(
            "iPhone не найден.\n"
            "Подключите его кабелем, разблокируйте экран и запустите ещё раз."
        )

    try:
        lockdown = await api["create_using_usbmux"](serial=devices[0].serial)
    except exc.NotTrustedError:
        raise SystemExit(
            "Телефон не доверяет компьютеру.\n"
            "Разблокируйте экран, нажмите «Доверять» и запустите ещё раз."
        )
    except exc.PasswordRequiredError:
        raise SystemExit("Разблокируйте iPhone паролем и запустите ещё раз.")

    info = lockdown.short_info
    name = info.get("DeviceName") or "iPhone"
    version = info.get("ProductVersion") or "?"
    return lockdown, f"{name} · iOS {version}"


def manual_instructions() -> None:
    say()
    say("Осталось включить переключатель вручную. На телефоне откройте:")
    say()
    say("    Настройки → Конфиденциальность и безопасность → Режим разработчика")
    say()
    say("Включите его и перезагрузите телефон.")


async def main() -> None:
    title("Режим разработчика iOS")

    from pymobiledevice3 import exceptions as exc
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.amfi import AmfiService
    from pymobiledevice3.usbmux import list_devices

    api = {"exc": exc, "create_using_usbmux": create_using_usbmux, "list_devices": list_devices}

    say("Ищу подключённый iPhone…")
    lockdown, description = await find_phone(api)

    try:
        say(f"  {description}")

        if await lockdown.get_developer_mode_status():
            say()
            say("Режим разработчика уже ВКЛЮЧЁН — делать ничего не нужно.")
            return

        say()
        say("Режим разработчика: ВЫКЛЮЧЕН")

        # Шаг 1. Показать пункт — быстро, безопасно и работает при любом пароле.
        say()
        say("Показываю пункт в настройках телефона…")
        await AmfiService(lockdown).reveal_developer_mode_option_in_ui()
        say("  Готово — пункт теперь виден в настройках.")

        # Шаг 2. Полностью автоматический путь, если пароля нет.
        say()
        say("Можно включить сразу отсюда, но телефон при этом ПЕРЕЗАГРУЗИТСЯ.")
        say("Если на нём стоит пароль, iOS это запретит — тогда включите вручную.")
        say()
        answer = input("Включить автоматически с перезагрузкой? [д/н]: ").strip().lower()

        if answer not in ("д", "да", "y", "yes"):
            manual_instructions()
            return

        say()
        say("Включаю. Телефон перезагрузится, не отключайте кабель…")
        try:
            await AmfiService(lockdown).enable_developer_mode()
        except exc.DeviceHasPasscodeSetError:
            say()
            say("iOS отказала: на телефоне установлен пароль.")
            say("Это нормально и обойти нельзя — но пункт уже показан.")
            manual_instructions()
            return
        except (exc.AmfiError, exc.DeveloperModeError) as error:
            say()
            say(f"Не получилось включить автоматически: {error}")
            manual_instructions()
            return

        say()
        say("Готово — режим разработчика ВКЛЮЧЁН.")

    finally:
        await lockdown.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except SystemExit as stop:
        say()
        say(str(stop))
        sys.exit(1)
    except KeyboardInterrupt:
        say()
        say("Отменено.")
        sys.exit(1)
    except Exception as error:  # noqa: BLE001 - последний рубеж, окно закроется с пояснением
        say()
        say(f"Неожиданная ошибка: {type(error).__name__}: {error}")
        sys.exit(1)
