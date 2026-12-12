# COLA Cloud CLI

Command-line interface for the [COLA Cloud API](https://colacloud.us) - Access the TTB COLA Registry from your terminal.

COLA Cloud provides access to the United States TTB (Alcohol and Tobacco Tax and Trade Bureau) Certificate of Label Approval registry, containing millions of label approval records.

COLA Cloud is an independent service that turns public TTB label approvals into searchable, enriched data. An approval record is not a unique product or proof of current retail availability. See the [product-data workflow and source limits](https://colacloud.us/product-enrichment) and [California wine recipe](https://colacloud.us/data/california-wine).

## Installation

```bash
# Install with pip
pip install colacloud-cli

# Or with uv
uv pip install colacloud-cli

# Or install from source
git clone https://github.com/cola-cloud-us/colacloud-cli.git
cd colacloud-cli
uv sync
```

After installation, the `cola` command will be available.

## Quick Start

1. **Get your API key** from [https://app.colacloud.us](https://app.colacloud.us)

2. **Configure the CLI:**
   ```bash
   cola config set-key
   # Enter your API key when prompted
   ```

3. **Retrieve one California-origin wine approval in a fixed date scope** (requires `jq`):
   ```bash
   cola colas list --product-type wine --origin California \
     --date-from 2026-08-01 --date-to 2026-08-31 --limit 1 --json > colas.json
   ttb_id=$(jq -r '.data[0].ttb_id // empty' colas.json)
   if [ -n "$ttb_id" ]; then cola colas get "$ttb_id" --json; fi
   ```
   An empty result is valid. This is one page of approval records, not all wines or proof of current sale.

## Commands

### Configuration

```bash
# Set your API key (prompts for input)
cola config set-key

# Set API key directly
cola config set-key --key "your-api-key"

# Show current configuration (API key is masked)
cola config show

# Clear configuration
cola config clear
```

You can also set the `COLACLOUD_API_KEY` environment variable instead of using the config file.

### COLAs

Search and retrieve COLA (Certificate of Label Approval) records.

```bash
# Full-text search
cola colas search "buffalo trace"

# List with filters
cola colas list --product-type wine --origin california

# Filter by date range
cola colas list --date-from 2024-01-01 --date-to 2024-12-31

# Filter by ABV
cola colas list --product-type "distilled spirits" --abv-min 40 --abv-max 50

# Filter by package and derived category
cola colas list --category Beer --derived-subcategory "Beer > Ale" \
  --container-type can --volume-unit "fluid ounces" --volume-min 12 --volume-max 16

# Search generic text, including applicant/company names
cola colas list -q "molson coors"

# Sort text searches by OpenSearch relevance score
cola colas list -q "bourbon" --sort relevance_desc

# Pagination
cola colas list -q "bourbon" --limit 50 --page 2

# Retrieve the ID discovered in the quickstart
cola colas get "$ttb_id"

# Keep all credited parties and locations for each activity
cola colas get "$ttb_id" --json | jq '.data.production_activities[]?'

# Output as JSON (for scripting)
cola colas list -q "whiskey" --json | jq '.data[].brand_name'
```

The detail view shows **Production activities** when rows are available. Each
row can identify a company, a location, a permit or a combination of these.
The permit can differ from the filing permit. A bottler's address may be its
business address. An empty array means no rows are available.
See the [production activity definitions](https://docs.colacloud.us/data-products/snowflake#cola_production_activities).

#### COLA Search Options

| Option | Description |
|--------|-------------|
| `-q, --query` | Generic text query across brand, product, permit, applicant/company, and related text |
| `--product-type` | Filter by TTB type: `malt beverage`, `wine`, `distilled spirits`; can be used multiple times |
| `--category` | Filter by derived category: `Beer`, `Wine`, `Liquor`; can be used multiple times |
| `--derived-subcategory` | Filter by derived category path prefix, such as `Beer > Ale` |
| `--origin` | Exact recorded country/state name; not business address or appellation |
| `--domestic-or-imported` | Filter by `domestic` or `imported` |
| `--status` | Filter by application status |
| `--brand` | Filter by brand name (partial match) |
| `--permit-number` | Filter by exact permit number |
| `--barcode` | Filter by exact main barcode value |
| `--date-from` | Earliest approval date, inclusive (YYYY-MM-DD) |
| `--date-to` | Latest approval date, inclusive (YYYY-MM-DD) |
| `--abv-min` | Minimum ABV percentage |
| `--abv-max` | Maximum ABV percentage |
| `--volume-unit` | Package volume unit; required with `--volume-min` or `--volume-max` |
| `--volume-min` | Minimum package volume |
| `--volume-max` | Maximum package volume |
| `--container-type` | Derived container type; can be used multiple times |
| `--limit` | Results on one page (1 through 100, default 20) |
| `--page` | Numbered page from 1 through 100 |
| `--cursor` | Empty string to start or the exact continuation to resume. Omit `--page`. |
| `--json` | Output as JSON |

### Search history and pagination

Each command reads one page. Ordinary COLA searches without dates start 365 days
ago. An exact 14-digit ID or a status of `expired`, `surrendered` or `revoked`
searches all available years. Explicit approval dates take precedence and exclude
undated filings. To include dated approvals back to 2005, use
`--date-from 2005-01-01`. The table view reports any automatic start date, even
on an empty page.

```bash
# Look up one filing, regardless of its approval year.
cola colas search 21066001000144 --limit 1

# Request at most two pages of one filing each. This example uses jq.
first=$(cola colas list --brand Ceria --product-type "malt beverage" \
  --date-from 2021-03-01 --date-to 2021-03-31 --limit 1 --cursor '' --json)
printf '%s\n' "$first" | jq -r '.data[].ttb_id'
if next=$(printf '%s\n' "$first" | jq -er '.pagination | select(.has_more) | .next_cursor // empty') && [ -n "$next" ]; then
  cola colas list --brand Ceria --product-type "malt beverage" \
    --date-from 2021-03-01 --date-to 2021-03-31 --limit 1 --cursor "$next" --json
fi
```

Use the default sort and retain the same filters and page size on every call.
Stop when `pagination.has_more` is false. A missing total means the count is
unknown. Each returned row uses one list record. The cursor option also works
with `cola colas search` and `cola permittees list`. See the
[registry reference](https://docs.colacloud.us/registry-reference).

### Permittees

Search and retrieve permittee (alcohol producer/importer) records.

```bash
# Search by company name
cola permittees list -q "diageo"

# Sort text searches by OpenSearch relevance score
cola permittees list -q "diageo" --sort relevance_desc

# Filter by state
cola permittees list --state KY

# Filter by active status
cola permittees list --state CA --active
cola permittees list --state NY --inactive

# Get detailed information about a specific permittee
cola permittees get NY-I-136

# Output as JSON
cola permittees list -q "distillery" --json
```

#### Permittee Search Options

| Option | Description |
|--------|-------------|
| `-q, --query` | Search by company name |
| `--state` | Filter by state (e.g., CA, NY, KY) |
| `--active/--inactive` | Filter by active status |
| `--limit` | Results on one page (1 through 100, default 20) |
| `--page` | Numbered page from 1 through 100 |
| `--cursor` | Empty string to start or the exact continuation to resume. Omit `--page`. |
| `--json` | Output as JSON |

### Barcode Lookup

Barcode lookup returns matching approval records from decoded label images. Codes may be missing or repeated across approvals; review the candidate records before treating a match as a product identity. The UPC example uses a code from the [existing whiskey evaluation sample](https://colacloud.us/data-packs/whiskey).

```bash
# Look up by UPC
cola barcode 869357000220

# Look up by EAN
cola barcode 5000281025155

# Output as JSON
cola barcode 869357000220 --json
```

### Usage Statistics

Check your API usage and limits.

```bash
# Show usage stats
cola usage

# Output as JSON
cola usage --json
```

## Output Examples

The following tables are illustrative, not verified record fixtures or current plan limits. For real records use the quickstart. Current searches may omit total/page counts.

### COLA List

```
$ cola colas search "buffalo trace"
+------------+-----------------+-----------------------+------------------+------------+
| TTB ID     | Brand           | Product               | Type             | Approved   |
+============+=================+=======================+==================+============+
| 24001234   | Buffalo Trace   | Kentucky Straight...  | distilled spirits| 2024-01-15 |
| 23098765   | Buffalo Trace   | Single Barrel...      | distilled spirits| 2023-12-01 |
+------------+-----------------+-----------------------+------------------+------------+
Showing 1-2 of 156 results (page 1 of 8)
```

### COLA Detail

```
$ cola colas get 24001234
+----------------------------------------------------------+
|                        24001234                           |
|                                                          |
|  Buffalo Trace                                           |
|  Kentucky Straight Bourbon Whiskey                       |
+----------------------------------------------------------+

Basic Information
  Product Type    distilled spirits
  Class           Whiskey
  Origin          Kentucky
  ABV             45.0%
  Volume          750 ml

Dates & Status
  Application     2024-01-10
  Approval        2024-01-15
  Status          approved

Permit Information
  Permit Number   KY-DSP-0019
  Application     Original Label
```

### Usage Stats

```
$ cola usage
+--------------------------------------------------+
|              API Usage Statistics                 |
+--------------------------------------------------+

  Tier              standard
  Current Period    2024-01
  Monthly Usage     1,234 / 10,000 (12.3%)
  Remaining         8,766
  Rate Limit        60 requests/minute
```

## JSON Output

Use `--json` to keep the API response intact, including pagination and search defaults. These examples summarize one page of results.

```bash
# Brand names in this page of bourbon text matches
cola colas list -q "bourbon" --json | jq -r '.data[].brand_name' | sort | uniq

# Count returned-page records by product type
cola colas list --json | jq '.data | group_by(.product_type) | map({type: .[0].product_type, count: length})'

# Export this page of permittees to CSV
cola permittees list --state KY --json | jq -r '.data[] | [.permit_number, .company_name, .company_state] | @csv'
```

## Configuration

The CLI stores configuration in `~/.colacloud/config.json`. The file is created with restrictive permissions (mode 600) to protect your API key.

### Environment Variables

| Variable | Description |
|----------|-------------|
| `COLACLOUD_API_KEY` | API key (takes precedence over config file) |

## Development

```bash
# Clone the repository
git clone https://github.com/cola-cloud-us/colacloud-cli.git
cd colacloud-cli

# Install dependencies
uv sync

# Run the CLI in development
uv run cola --help

# Run tests
uv run pytest

# Format code
uv run black .
uv run isort .
```

## License

MIT License covers this CLI; see [LICENSE](LICENSE). Data and label artwork have separate rights and terms.

## Links

- [COLA Cloud Website](https://colacloud.us)
- [API Documentation](https://docs.colacloud.us/api-reference)
- [GitHub Repository](https://github.com/cola-cloud-us/colacloud-cli)

Public support: help@colacloud.us

### Applicant trade names

`cola colas get <ttb_id>` displays **Trade name used on label** when available.
The JSON output of `colas get` and `colas list` includes `applicant_trade_name`.
This is the applicant DBA/trade name explicitly marked “Used on label” in the
captured TTB form, separate from the brand and legal company. Null means no
unambiguous marked value was captured. Select cohorts with `--permit-number`,
`--date-from` and `--date-to`. Continue with `--page` or `--cursor`.

## Certificate trust security update

This release requires `certifi>=2026.10.19` to remove trust paths affected by the
October 2026 eMudhra CA compromise. Upgrade this package and `certifi` in existing
environments. Explicit custom CA bundles remain the caller's responsibility.
