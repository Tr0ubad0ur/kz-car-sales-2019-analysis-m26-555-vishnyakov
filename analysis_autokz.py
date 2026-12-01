"""EDA рынка и анализ позиции «Меркур Авто» (Mercur Auto) по очищенному датасету.

Запуск:  python analysis_autokz.py autokz2019_clean.csv
Графики сохраняются в папку charts/.
"""

import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

OUR = "Mercur Auto"
os.makedirs("charts", exist_ok=True)
df = pd.read_csv(sys.argv[1], parse_dates=["sale_date"])
ours = df[df["company"] == OUR]


def save(name):
    plt.tight_layout()
    plt.savefig(f"charts/{name}.png", dpi=130)
    plt.close()


# ---------- EDA рынка ----------
df["price_usd"].clip(upper=df["price_usd"].quantile(0.99)).plot.hist(bins=50)
plt.title("Распределение цены (USD, до 99-го перцентиля)")
save("01_price_hist")

df["engine_volume"].dropna().plot.hist(bins=30)
plt.title("Объём двигателя, л")
save("02_engine_hist")

df["manufacture_year"].value_counts().sort_index().plot.bar()
plt.title("Год выпуска (число строк)")
save("03_manufacture_year")

df.groupby("brand")["quantity"].sum().nlargest(10).sort_values().plot.barh()
plt.title("Топ-10 брендов по количеству продаж")
save("04_top_brands")

df.groupby("region")["quantity"].sum().nlargest(10).sort_values().plot.barh()
plt.title("Топ-10 регионов по количеству продаж")
save("05_top_regions")

monthly = df.groupby("sale_date")["quantity"].sum()
monthly.plot(marker="o", label="Рынок")
plt.title("Продажи рынка по месяцам, шт.")
save("06_monthly_market")


# ---------- «Меркур Авто» vs рынок ----------
def share_table(col):
    mkt = df.groupby(col, observed=True)["quantity"].sum()
    our = ours.groupby(col, observed=True)["quantity"].sum()
    t = pd.DataFrame({"market": mkt, "ours": our}).fillna(0)
    t["market_%"] = t["market"] / t["market"].sum() * 100
    t["ours_%"] = t["ours"] / t["ours"].sum() * 100
    t["our_market_share_%"] = t["ours"] / t["market"] * 100
    return t.sort_values("ours", ascending=False).round(2)


units_mkt, units_our = df["quantity"].sum(), ours["quantity"].sum()
print(f"Доля рынка (шт.):   {units_our / units_mkt * 100:.2f}%")
print(
    f"Доля рынка (USD):   {ours['total_usd'].sum() / df['total_usd'].sum() * 100:.2f}%"
)
print(f"Средний чек рынок:  {df['total_usd'].sum() / units_mkt:,.0f} USD за авто")
print(f"Средний чек Mercur: {ours['total_usd'].sum() / units_our:,.0f} USD за авто")

for col in ["brand", "region", "class_2013", "transmission", "drive_type", "country"]:
    print(f"\n--- {col} ---")
    print(share_table(col).head(8))

fig, axes = plt.subplots(1, 2, figsize=(11, 4))
ours.groupby("sale_date")["quantity"].sum().plot(marker="o", ax=axes[0])
axes[0].set_title("Mercur Auto: продажи по месяцам, шт.")
ours.groupby("brand")["quantity"].sum().plot.bar(ax=axes[1])
axes[1].set_title("Mercur Auto: продажи по брендам, шт.")
save("07_mercur_overview")

cmp = (
    pd.DataFrame(
        {
            "Рынок": df["transmission"].value_counts(normalize=True),
            "Mercur Auto": ours["transmission"].value_counts(normalize=True),
        }
    )
    * 100
)
cmp.plot.bar()
plt.title("Тип трансмиссии, % строк")
save("08_transmission_compare")
