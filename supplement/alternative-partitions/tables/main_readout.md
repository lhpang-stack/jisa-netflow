# Alternate-partition sensitivity at the nominal 1% operating point

Each of the four partitions retains all 285,000 historical exploratory rows. Each balances the test role to 30,000 attacks and 30,000 normal observations. The preprocessing transform is fitted anew on the 50,000 normal training-role observations. The same five inner seeds are paired within each partition. The two partitions of each domain reuse the same row pool.

| Domain | Outer seed | AE recall | GC recall | Hard recall | GC − AE | Positive seed pairs | Hard − AE | Positive seed pairs | GC − hard |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| CSE | 20261125 | 0.2967 | 0.5415 | 0.4686 | +0.2448 | 5/5 | +0.1719 | 5/5 | +0.0729 |
| CSE | 20261126 | 0.3552 | 0.5001 | 0.5041 | +0.1448 | 5/5 | +0.1489 | 5/5 | -0.0041 |
| ToN | 20261125 | 0.1954 | 0.2756 | 0.2386 | +0.0802 | 5/5 | +0.0431 | 5/5 | +0.0371 |
| ToN | 20261126 | 0.1964 | 0.2622 | 0.2515 | +0.0658 | 5/5 | +0.0552 | 5/5 | +0.0106 |

The following evaluation repeats calibration and candidate selection after excluding overlaps in development roles. The selected models are compared on the same retained test rows within each inner seed. The retained population can vary with the selected hard support.

| Domain | Outer seed | Retained attacks (range) | Retained normal (range) | GC − AE | Hard − AE | GC − hard |
|---|---:|---:|---:|---:|---:|---:|
| CSE | 20261125 | 29985–29993 | 29738–29919 | +0.2331 | +0.1053 | +0.1279 |
| CSE | 20261126 | 10185–29992 | 6185–29950 | +0.1282 | +0.0650 | +0.0632 |
| ToN | 20261125 | 29918 | 29977 | +0.0804 | +0.0433 | +0.0372 |
| ToN | 20261126 | 29904 | 29976–29980 | +0.0660 | +0.0556 | +0.0104 |

All effects in both tables are differences in absolute recall. Detailed seed-specific confusion counts, observed FPRs at both operating points, standardized partial AUCs, and family denominators are in the companion CSV files. The 20 outer/inner combinations provide four separate five-seed summaries. Early-stopping overlap is quantified separately in early_stopping_cohort.csv.
