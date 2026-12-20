# -*- coding: utf-8 -*-
"""Сравнение двух ConfigDumpInfo.xml (старая и новая полная выгрузка исходников конфигурации).

  Запуск из корня исходников конфигурации (где Configuration.xml):
  python cdi_diff.py <старый ConfigDumpInfo.xml> <новый ConfigDumpInfo.xml> [--delete-script delete.ps1] [--root <корень>]

Печатает Deleted/Added/Modified (по имени и configVersion).
С --delete-script формирует PowerShell-скрипт, который при запуске из КОРНЯ ИСХОДНИКОВ
(там, где Configuration.xml) удаляет файлы и каталоги удалённых объектов.
--root <корень исходников> — в списке «будет удалено» оставить только существующие пути.
Удалённые реквизиты, ТЧ, измерения, значения перечислений и т.п. файлов не имеют —
они исчезают вместе с передачей изменённого корневого XML объекта (Modified).
"""
import argparse, sys
import xml.etree.ElementTree as ET

sys.stdout.reconfigure(encoding="utf-8")
NS = "{http://v8.1c.ru/8.3/xcf/dumpinfo}Metadata"

# тип метаданных -> каталог верхнего уровня
TOP = {
    "Catalog": "Catalogs", "Document": "Documents", "Enum": "Enums", "Constant": "Constants",
    "InformationRegister": "InformationRegisters", "AccumulationRegister": "AccumulationRegisters",
    "AccountingRegister": "AccountingRegisters", "CalculationRegister": "CalculationRegisters",
    "ChartOfAccounts": "ChartsOfAccounts", "ChartOfCharacteristicTypes": "ChartsOfCharacteristicTypes",
    "ChartOfCalculationTypes": "ChartsOfCalculationTypes", "BusinessProcess": "BusinessProcesses",
    "Task": "Tasks", "ExchangePlan": "ExchangePlans", "DocumentJournal": "DocumentJournals",
    "Report": "Reports", "DataProcessor": "DataProcessors", "CommonModule": "CommonModules",
    "ScheduledJob": "ScheduledJobs", "EventSubscription": "EventSubscriptions",
    "HTTPService": "HTTPServices", "WebService": "WebServices", "DefinedType": "DefinedTypes",
    "Role": "Roles", "Subsystem": "Subsystems", "CommonForm": "CommonForms",
    "CommonTemplate": "CommonTemplates", "CommonPicture": "CommonPictures",
    "CommonAttribute": "CommonAttributes", "CommonCommand": "CommonCommands",
    "CommandGroup": "CommandGroups", "SessionParameter": "SessionParameters",
    "FunctionalOption": "FunctionalOptions", "FunctionalOptionsParameter": "FunctionalOptionsParameters",
    "Sequence": "Sequences", "FilterCriterion": "FilterCriteria", "SettingsStorage": "SettingsStorages",
    "XDTOPackage": "XDTOPackages", "WSReference": "WSReferences", "StyleItem": "StyleItems",
    "Style": "Styles", "Language": "Languages", "ExternalDataSource": "ExternalDataSources",
    "DocumentNumerator": "DocumentNumerators",
}
# подчинённые объекты, у которых есть собственные файлы
CHILD = {"Form": "Forms", "Template": "Templates", "Command": "Commands", "Subsystem": "Subsystems"}


def load(path):
    return {e.get("name"): e.get("configVersion") for e in ET.parse(path).getroot().iter(NS)}


def file_targets(name):
    """Имя из ConfigDumpInfo -> относительный путь без расширения (или None, если у элемента нет своих файлов)."""
    parts = name.split(".")
    if len(parts) < 2 or parts[0] not in TOP:
        return None
    path = [TOP[parts[0]], parts[1]]
    rest = parts[2:]
    if len(rest) % 2:                      # нечётный хвост: ...Form.X.Form, ...Command.X.CommandModule — части файла
        return None
    for i in range(0, len(rest), 2):
        if rest[i] not in CHILD:           # Attribute, TabularSection, Dimension, EnumValue … — файлов нет
            return None
        path += [CHILD[rest[i]], rest[i + 1]]
    return "/".join(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old"); ap.add_argument("new")
    ap.add_argument("--delete-script", default="delete_removed.ps1", help="куда записать PowerShell-скрипт удаления (по умолчанию ./delete_removed.ps1)")
    ap.add_argument("--root", default=".", help="корень исходников (по умолчанию текущий каталог)")
    a = ap.parse_args()
    old, new = load(a.old), load(a.new)
    deleted = sorted(set(old) - set(new))
    for n in deleted: print("Deleted:", n)
    for n in sorted(set(new) - set(old)): print("Added:", n)
    for n in sorted(set(old) & set(new)):
        if old[n] != new[n]: print("Modified:", n)

    if True:
        targets = {t for t in (file_targets(n) for n in deleted) if t}
        targets = sorted(t for t in targets if not any(t != x and t.startswith(x + "/") for x in targets))
        import os
        print("\nБудет удалено (пути относительно корня исходников; каталоги — целиком):")
        for t in targets:
            for rel, is_dir in ((t + ".xml", False), (t, True)):
                if a.root:
                    full = os.path.join(a.root, *rel.split("/"))
                    if not os.path.exists(full):
                        continue
                    extra = ""
                    if is_dir:
                        n = sum(len(f) for _, _, f in os.walk(full))
                        extra = f"  ({n} файл(ов))"
                else:
                    extra = ""
                print("  " + rel + ("/" if is_dir else "") + extra)
        lines = [
            "# Автогенерация cdi_diff.py. Запускать из корня исходников конфигурации (где Configuration.xml).",
            "$ErrorActionPreference = 'Stop'",
            "if (-not (Test-Path -LiteralPath 'Configuration.xml')) { throw 'Запускать из корня исходников (нет Configuration.xml)' }",
            "function Remove-IfExists([string]$p) { if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Recurse -Force; \"удалено: $p\" } }",
        ]
        for t in targets:
            lines.append(f"Remove-IfExists '{t}.xml'")
            lines.append(f"Remove-IfExists '{t}'")
        lines += [
            "# убрать каталоги, оставшиеся пустыми",
            "do { $e = Get-ChildItem -Directory -Recurse | Where-Object { -not (Get-ChildItem -LiteralPath $_.FullName -Force) }; $e | ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force; \"удалён пустой каталог: $($_.FullName)\" } } while ($e)",
        ]
        with open(a.delete_script, "w", encoding="utf-8-sig", newline="\r\n") as f:
            f.write("\r\n".join(lines) + "\r\n")
        print(f"\nСкрипт удаления: {a.delete_script} ({len(targets)} объектов)")


main()
