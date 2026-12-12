"""Очистка данных о продажах автомобилей в Казахстане за 9 месяцев 2019 года.

Запуск:  python clean_autokz.py autokz2019.csv autokz2019_clean.csv
"""

import re
import sys

import pandas as pd

# ---------- Справочники ----------
COLUMNS_RU_EN = {
    "Год": "year",
    "Месяц": "month",
    "Компания": "company",
    "Бренд": "brand",
    "Модель": "model",
    "Год выпуска": "manufacture_year",
    "Страна-производитель": "country",
    "Вид топлива": "fuel_type",
    "Объём двиг, л,": "engine_volume",
    "Коробка передач": "transmission",
    "Тип привода": "drive_type",
    "Регион": "region",
    "Количество": "quantity",
    "Цена, USD": "price_usd",
    "Продажа, USD": "total_usd",
    "Область": "oblast",
    "Сегментация 2013": "segment_2013",
    "Класс 2013": "class_2013",
}
# Столбцы из задания: Дилер, Тип платежа, Сегмент, Сегмент ЕПР, Локализация,
# Тип клиента, Модификация (в файле они называются чуть иначе)
DROP_COLUMNS = [
    "Наименование дилерского центра",  # Дилер
    "Форма расчета",  # Тип платежа
    "Сегмент",
    "Сегментация Eng",  # Сегмент ЕПР
    "Локализация производства",
    "Тип клиента",
    "Модификация",
]

MONTHS = {
    "Январь": 1,
    "Февраль": 2,
    "Март": 3,
    "Апрель": 4,
    "Май": 5,
    "Июнь": 6,
    "Июль": 7,
    "Август": 8,
    "Сентябрь": 9,
}

COUNTRY_ALPHA3 = {
    "Республика Казахстан": "KAZ",
    "Российская Федерация": "RUS",
    "Япония": "JPN",
    "Турция": "TUR",
    "Таиланд": "THA",
    "США": "USA",
    "Германия": "DEU",
    "UK": "GBR",
    "Китай": "CHN",
    "Узбекистан": "UZB",
    "Австрия": "AUT",
    "Швеция": "SWE",
    "Корея": "KOR",
    "Нидерланды": "NLD",
    "Испания": "ESP",
    "Польша": "POL",
    "Бельгия": "BEL",
    "Венгрия": "HUN",
    "Белоруссия": "BLR",
}
FUEL_MAP = {
    "бензин": "F",
    "дизель": "D",
    "электро": "E",
    "электричество": "E",
    "гибрид": "HYB",
}

# Кириллица, похожая на латиницу (в данных встречаются "АТ", "МТ", "вAриATор")
CYR2LAT = str.maketrans("АВЕКМНОРСТХ", "ABEKMHOPCTX")

COMPANY_MAP = {  # неявные дубликаты -> единое название
    "Mercur Autos": "Mercur Auto",
    "Автокапитал": "Autokapital",
    "ММС Рус": "MMC RUS",
    "Хино Моторс Казахстан": "Hino Motors",
    "Каспиан Моторс": "Caspian Motors",
    "Равон Моторс Казахстан": "Ravon Motors Kazakhstan",
    "Ravon Motors Kazakstan": "Ravon Motors Kazakhstan",
}

BULK_THRESHOLD = 20  # шт. в одной строке: считаем оптовой продажей


# ---------- Функции очистки ----------
def map_drive(value):
    """Приводит тип привода к 4WD / FWD / RWD / 2WD."""
    if pd.isna(value):
        return pd.NA
    v = str(value).lower().replace("х", "x").replace(" ", "")  # рус. "х" -> лат.
    if v in {"4wd", "полный", "awd", "quattro", "4motion", "4x4"}:
        return "4WD"
    if v in {"fwd", "ff", "передний", "передний(ff)"}:
        return "FWD"
    if v in {"rwd", "задний"}:
        return "RWD"
    if v in {"2wd", "4x2", "4x2.2"}:
        return "2WD"  # неизвестно, передний или задний
    return pd.NA  # мусор: '0', '#Н/Д', 'Астана'


def map_transmission(value):
    """Сводит ~84 написания к двум категориям: Автомат / Механика."""
    if pd.isna(value):
        return pd.NA
    v = str(value).upper().replace(" ", "").replace("/", "")
    # Русские аббревиатуры проверяем до замены кириллицы на латиницу
    if "АКП" in v:
        return "Автомат"
    if "МКП" in v:
        return "Механика"
    v = v.translate(CYR2LAT)
    if any(
        t in v
        for t in ("AT", "CVT", "DSG", "DCT", "PDK", "AMT", "TRONIC", "POWERSHIFT")
    ):
        return "Автомат"
    if "MT" in v or "MEX" in v or re.fullmatch(r"\dM", v):
        return "Механика"
    if re.fullmatch(r"\d?A", v):  # '6A'
        return "Автомат"
    return pd.NA  # '4WD', '0', 'РЕДУКТОР' и т.п.


def clean_engine_volume(row):
    """Объём двигателя в литрах (float). Аномалии -> NaN или правило по модели."""
    raw = row["engine_volume"]
    if pd.isna(raw):
        return float("nan")
    s = str(raw).upper().replace(",", ".")
    if "Л.С" in s or "KWH" in s:  # мощность или ёмкость батареи, а не объём
        return float("nan")
    m = re.search(r"\d+\.?\d*", s)
    if not m:  # 'AT', 'MT' — сдвиг столбцов
        return float("nan")
    value = float(m.group())
    if row["brand"] == "Chevrolet" and row["model"] == "Niva":
        return 1.7
    if value == 0:  # 0 — заглушка вместо пропуска
        return float("nan")
    return round(value, 1)  # 1,596 -> 1.6


def clean(df):
    n0 = len(df)
    df = df.drop(columns=DROP_COLUMNS).rename(columns=COLUMNS_RU_EN)
    df = df.dropna(how="all")
    df = df.drop_duplicates()
    print(f"Строк: {n0} -> {len(df)} (удалено дубликатов: {n0 - len(df)})")

    # Страна, топливо, привод, коробка
    df["country"] = df["country"].str.strip().map(COUNTRY_ALPHA3)
    df["fuel_type"] = df["fuel_type"].str.strip().str.lower().map(FUEL_MAP)
    df["drive_type"] = df["drive_type"].map(map_drive)
    df["transmission"] = df["transmission"].map(map_transmission)

    # Объём двигателя
    df["engine_volume"] = df.apply(clean_engine_volume, axis=1)

    # Год выпуска: '2 019' (с неразрывным пробелом) -> 2019
    df["manufacture_year"] = pd.to_numeric(
        df["manufacture_year"].str.replace(r"\s", "", regex=True), errors="coerce"
    ).astype("Int64")

    # Числа: восстанавливаем пропущенное количество из суммы и цены
    df["quantity"] = df["quantity"].fillna((df["total_usd"] / df["price_usd"]).round())
    df["is_return"] = df["quantity"] < 0
    df["is_bulk"] = df["quantity"] >= BULK_THRESHOLD

    # Дата продажи: последний день месяца
    df["sale_date"] = pd.to_datetime(
        {"year": df["year"], "month": df["month"].map(MONTHS), "day": 1}
    ) + pd.offsets.MonthEnd(0)
    df = df.drop(columns=["year", "month"])

    # Компания и география
    df["company"] = df["company"].str.strip().replace(COMPANY_MAP)
    for col in ("region", "oblast"):
        df[col] = df[col].str.strip().str.title()

    # Типы
    for col in (
        "fuel_type",
        "transmission",
        "drive_type",
        "segment_2013",
        "class_2013",
    ):
        df[col] = df[col].astype("category")

    # Повторы, появившиеся после нормализации, не удаляем (см. ноутбук)
    print(f"Повторов после нормализации (оставлены): {df.duplicated().sum()}")
    return df


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    raw = pd.read_csv(src, sep=";", decimal=",")
    result = clean(raw)
    # Контроль того, что осталось пропущенным / подозрительным
    print(result.isna().sum()[lambda s: s > 0])
    print("Объём > 6 л:", (result["engine_volume"] > 6).sum())
    result.to_csv(dst, index=False, encoding="utf-8-sig")
    print("Сохранено:", dst, result.shape)
