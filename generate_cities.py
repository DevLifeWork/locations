import json
import os
import requests
from typing import List, Dict
import time
import csv
try:
    import geonamescache
    GEONAMES_AVAILABLE = True
except ImportError:
    GEONAMES_AVAILABLE = False
    print("geonamescache not installed. Install with: pip install geonamescache")

def load_countries() -> List[Dict]:
    """Load countries from countries.json"""
    with open('countries.json', 'r', encoding='utf-8') as f:
        return json.load(f)

def load_cities_from_geonames_api() -> Dict[str, List[Dict]]:
    """Load cities from GeoNames API using feature code P (city only, no districts)"""
    # GeoNames API - feature code P = city (populated place)
    # This ensures we only get cities, not districts/wards
    geonames_username = "demo"  # Free tier, can register for more requests
    
    try:
        print("Loading cities from GeoNames API (feature code P = cities only)...")
        countries = load_countries()
        cities_by_country = {}
        
        for country in countries:
            country_code = country['cca2']
            country_name = country['name']
            
            # Search for cities (feature code P) in this country
            url = f"http://api.geonames.org/searchJSON"
            params = {
                'country': country_code,
                'featureCode': 'P',  # P = city, populated place
                'maxRows': 1000,
                'username': geonames_username,
                'style': 'FULL'
            }
            
            try:
                response = requests.get(url, params=params, timeout=30)
                if response.status_code == 200:
                    data = response.json()
                    cities_list = []
                    
                    if 'geonames' in data:
                        for place in data['geonames']:
                            cities_list.append({
                                "name": place.get('name', ''),
                                "nativeName": place.get('name', ''),
                                "state": place.get('adminName1', ''),
                                "latitude": place.get('lat'),
                                "longitude": place.get('lng')
                            })
                    
                    if cities_list:
                        cities_by_country[country_code] = cities_list
                        print(f"  Loaded {len(cities_list)} cities for {country_name}")
                
                # Rate limiting - be nice to the API
                time.sleep(0.2)
            except Exception as e:
                print(f"  Error loading {country_name}: {e}")
                continue
        
        print(f"Loaded {sum(len(c) for c in cities_by_country.values())} cities from GeoNames API")
        return cities_by_country
    except Exception as e:
        print(f"Error using GeoNames API: {e}")
        return {}

def load_cities_from_geonamescache() -> Dict[str, List[Dict]]:
    """Load cities from geonamescache library (only cities, no districts)"""
    if not GEONAMES_AVAILABLE:
        return {}
    
    try:
        print("Loading cities from geonamescache...")
        gc = geonamescache.GeonamesCache()
        cities = gc.get_cities()
        
        # Get US states for reference (only US has this method)
        us_states = {}
        try:
            us_states_data = gc.get_us_states()
            us_states = {v['code']: v['name'] for v in us_states_data.values()}
        except:
            pass
        
        cities_by_country = {}
        for city_id, city_info in cities.items():
            country_code = city_info.get('countrycode', '').upper()
            if country_code and len(country_code) == 2:
                if country_code not in cities_by_country:
                    cities_by_country[country_code] = []
                
                city_name = city_info.get('name', '')
                population = city_info.get('population', 0)
                
                # Skip if name contains district/ward keywords (even if population is high)
                name_lower = city_name.lower()
                if any(keyword in name_lower for keyword in ['huyện', 'huyen', 'quận', 'quan', 'district', 'ward']):
                    continue
                
                # Filter by population - only major cities (population > 50000)
                # This ensures we only get real cities, not small towns
                if not population or population < 50000:
                    continue
                
                # geonamescache doesn't have nativeName, use name
                native_name = city_name
                
                # Get admin1 (state/province) name
                admin1_code = city_info.get('admin1code', '')
                state = ''
                if admin1_code:
                    # For US, use the states mapping
                    if country_code == 'US' and admin1_code in us_states:
                        state = us_states[admin1_code]
                    else:
                        # For other countries, just use the code (can't get name easily)
                        state = admin1_code
                
                lat = city_info.get('latitude')
                lon = city_info.get('longitude')
                
                cities_by_country[country_code].append({
                    "name": city_name,
                    "nativeName": native_name,
                    "state": state,
                    "latitude": float(lat) if lat is not None else None,
                    "longitude": float(lon) if lon is not None else None
                })
        
        print(f"Loaded {sum(len(c) for c in cities_by_country.values())} cities from geonamescache")
        return cities_by_country
    except Exception as e:
        print(f"Error loading from geonamescache: {e}")
        import traceback
        traceback.print_exc()
        return {}

def load_cities_with_mapping(json_file: str) -> Dict[str, List[Dict]]:
    """Load cities from nested JSON and map via states/countries"""
    cities_by_country = {}
    try:
        # Try to download states and countries mapping
        states_url = "https://raw.githubusercontent.com/hiiamrohit/Countries-States-Cities-database/master/states.json"
        countries_url = "https://raw.githubusercontent.com/hiiamrohit/Countries-States-Cities-database/master/countries.json"
        
        # Download mapping files
        states_map = {}
        country_map = {}
        
        try:
            response = requests.get(states_url, timeout=30)
            if response.status_code == 200:
                states_data = response.json()
                if isinstance(states_data, dict) and 'states' in states_data:
                    for state in states_data['states']:
                        states_map[state.get('id')] = state.get('country_id')
        except:
            pass
        
        try:
            response = requests.get(countries_url, timeout=30)
            if response.status_code == 200:
                countries_data = response.json()
                if isinstance(countries_data, dict) and 'countries' in countries_data:
                    for country in countries_data['countries']:
                        country_map[country.get('id')] = country.get('iso2', '').upper()
        except:
            pass
        
        # Load cities
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        cities_list = data.get('cities', [])
        if not cities_list:
            return {}
        
        # Map cities to countries via states
        for city in cities_list:
            state_id = city.get('state_id')
            if state_id and state_id in states_map:
                country_id = states_map[state_id]
                if country_id and country_id in country_map:
                    country_code = country_map[country_id]
                    if country_code and len(country_code) == 2:
                        if country_code not in cities_by_country:
                            cities_by_country[country_code] = []
                        
                        cities_by_country[country_code].append({
                            "name": city.get('name', ''),
                            "nativeName": city.get('name', ''),  # Default to name if no native name
                            "state": "",  # Will need state mapping too
                            "latitude": None,
                            "longitude": None
                        })
        
        return cities_by_country
    except Exception as e:
        print(f"Error loading with mapping: {e}")
        import traceback
        traceback.print_exc()
        return {}

def is_city(name: str, city_type: str = None, level: str = None) -> bool:
    """Check if an entry is a city (not a district/ward)"""
    name_lower = name.lower()
    
    # Filter out districts/wards by name patterns
    exclude_patterns = [
        'huyện', 'huyen', 'quận', 'quan', 'district', 'ward', 'phường', 'phuong', 
        'xã', 'xa', 'commune', 'municipality', 'township', 'county', 'prefecture',
        'thị trấn', 'thi tran', 'ấp', 'ap', 'xóm', 'xom', 'town', 'village'
    ]
    
    for pattern in exclude_patterns:
        if pattern in name_lower:
            return False
    
    # Filter out known districts/wards of major cities in Vietnam
    vietnam_districts = [
        'tây hồ', 'hoàn kiếm', 'ba đình', 'đống đa', 'hai bà trưng', 'hoàng mai',
        'long biên', 'nam từ liêm', 'bắc từ liêm', 'cầu giấy', 'thanh xuân',
        'thủ đức', 'củ chi', 'cần giờ', 'nhà bè', 'bình tân', 'tân phú',
        'tân bình', 'phú nhuận', 'gò vấp', 'bình thạnh', 'quận 1', 'quận 2',
        'quận 3', 'quận 4', 'quận 5', 'quận 6', 'quận 7', 'quận 8', 'quận 9',
        'quận 10', 'quận 11', 'quận 12', 'quận bốn', 'quận sáu', 'quận năm',
        'quận mười một', 'quận mười', 'quận ba'
    ]
    
    if name_lower in vietnam_districts:
        return False
    
    # If type field exists, use it
    if city_type:
        type_lower = city_type.lower()
        # Accept city, town, village but not district, ward, etc.
        if 'city' in type_lower or 'town' in type_lower:
            return True
        if 'district' in type_lower or 'ward' in type_lower or 'county' in type_lower:
            return False
    
    # If level field exists, prefer higher levels (1-3 are usually cities)
    if level:
        try:
            level_num = int(level)
            # Level 1-3 are usually cities, higher numbers are districts/wards
            if level_num > 3:
                return False
        except:
            pass
    
    return True

def load_cities_from_csv(csv_file: str) -> Dict[str, List[Dict]]:
    """Load cities from CSV file, filtering out districts/wards"""
    cities_by_country = {}
    excluded_count = 0
    try:
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                country_code = row.get('country_code', row.get('iso2', '')).upper()
                if country_code and len(country_code) == 2:
                    city_name = row.get('name', '')
                    city_type = row.get('type', '')
                    level = row.get('level', '')
                    
                    # Filter out districts/wards
                    if not is_city(city_name, city_type, level):
                        excluded_count += 1
                        continue
                    
                    if country_code not in cities_by_country:
                        cities_by_country[country_code] = []
                    
                    # Use 'native' field if available, otherwise use name
                    native_name = row.get('native', row.get('name_local', row.get('nativeName', city_name)))
                    state = row.get('state_name', row.get('state', ''))
                    
                    try:
                        lat = float(row.get('latitude', row.get('lat', 0))) if row.get('latitude') or row.get('lat') else None
                        lon = float(row.get('longitude', row.get('lng', row.get('lon', 0)))) if row.get('longitude') or row.get('lng') or row.get('lon') else None
                    except:
                        lat = None
                        lon = None
                    
                    cities_by_country[country_code].append({
                        "name": city_name,
                        "nativeName": native_name,
                        "state": state,
                        "latitude": lat,
                        "longitude": lon
                    })
        
        if excluded_count > 0:
            print(f"Filtered out {excluded_count} districts/wards, kept only cities")
        return cities_by_country
    except Exception as e:
        print(f"Error loading CSV: {e}")
        import traceback
        traceback.print_exc()
        return {}

def fetch_cities_from_api(country_code: str) -> List[Dict]:
    """
    Fetch cities for a country using REST Countries API and Geonames API
    This is a fallback method - we'll use a dataset approach instead
    """
    # This would require API keys, so we'll use a dataset approach
    return []

def load_states_from_full_dataset() -> Dict[str, Dict]:
    """Load countries and states from countries_states_cities_full.json"""
    local_file = "countries_states_cities_full.json"
    
    if not os.path.exists(local_file):
        print(f"File {local_file} not found!")
        return {}
    
    try:
        print(f"Loading countries and states from {local_file}...")
        with open(local_file, 'r', encoding='utf-8') as f:
            countries_data = json.load(f)
        
        result = {}
        for country in countries_data:
            iso2 = country.get('iso2', '').upper()
            if not iso2 or len(iso2) != 2:
                continue
            
            # Country info: iso3, iso2, name, native
            country_info = {
                "iso3": country.get('iso3', ''),
                "iso2": iso2,
                "name": country.get('name', ''),
                "native": country.get('native', '')
            }
            
            # States: iso2, name, native, latitude, longitude
            states_list = []
            for state in country.get('states', []):
                states_list.append({
                    "iso2": state.get('iso2', ''),
                    "name": state.get('name', ''),
                    "native": state.get('native', ''),
                    "latitude": state.get('latitude'),
                    "longitude": state.get('longitude')
                })
            
            result[iso2] = {
                "country": country_info,
                "states": states_list
            }
        
        print(f"Loaded {len(result)} countries with {sum(len(r['states']) for r in result.values())} states")
        return result
    except Exception as e:
        print(f"Error loading dataset: {e}")
        import traceback
        traceback.print_exc()
        return {}

def load_cities_from_simplemaps() -> Dict[str, List[Dict]]:
    """Load cities from SimpleMaps World Cities Database (only cities, no districts)"""
    # SimpleMaps basic world cities - only major cities
    dataset_url = "https://raw.githubusercontent.com/plotly/datasets/master/2014_world_gdp_with_codes.csv"
    # Actually, let's use a better source - try worldcities.json from a public repo
    simplemaps_url = "https://raw.githubusercontent.com/simplemaps/data/master/world-cities/basic/worldcities.json"
    local_file = "simplemaps_worldcities.json"
    
    if not os.path.exists(local_file):
        print("Downloading SimpleMaps world cities dataset...")
        try:
            # Try multiple SimpleMaps sources
            urls = [
                "https://raw.githubusercontent.com/lutangar/cities.json/master/cities.json",
                simplemaps_url
            ]
            downloaded = False
            for url in urls:
                try:
                    response = requests.get(url, timeout=60)
                    if response.status_code == 200:
                        with open(local_file, 'w', encoding='utf-8') as f:
                            f.write(response.text)
                        print("Dataset downloaded successfully!")
                        downloaded = True
                        break
                except:
                    continue
            
            if not downloaded:
                print("Could not download SimpleMaps dataset")
                return {}
        except Exception as e:
            print(f"Error downloading dataset: {e}")
            return {}
    
    try:
        print("Loading cities from SimpleMaps dataset...")
        with open(local_file, 'r', encoding='utf-8') as f:
            cities_data = json.load(f)
        
        cities_by_country = {}
        for city in cities_data:
            country_code = city.get('country', city.get('iso2', '')).upper()
            if country_code and len(country_code) == 2:
                if country_code not in cities_by_country:
                    cities_by_country[country_code] = []
                
                cities_by_country[country_code].append({
                    "name": city.get('name', ''),
                    "nativeName": city.get('name', ''),
                    "state": city.get('admin_name', city.get('state', '')),
                    "latitude": city.get('lat', city.get('latitude')),
                    "longitude": city.get('lng', city.get('longitude'))
                })
        
        print(f"Loaded {sum(len(c) for c in cities_by_country.values())} cities from SimpleMaps")
        return cities_by_country
    except Exception as e:
        print(f"Error loading dataset: {e}")
        import traceback
        traceback.print_exc()
        return {}

def load_world_cities_dataset() -> Dict[str, Dict]:
    """
    Load countries and states from countries_states_cities_full.json
    """
    result = load_states_from_full_dataset()
    return result
    
    # Try GeoNames API - feature code P ensures only cities, no districts
    result = load_cities_from_geonames_api()
    if result:
        return result
    
    # Fallback to geonamescache
    if GEONAMES_AVAILABLE:
        result = load_cities_from_geonamescache()
        if result:
            return result
    
    # Fallback to SimpleMaps
    result = load_cities_from_simplemaps()
    if result:
        return result
    # Try multiple sources - using sources with country_code field
    dataset_urls = [
        "https://raw.githubusercontent.com/dr5hn/countries-states-cities-database/master/json/cities.json",
        "https://raw.githubusercontent.com/hiiamrohit/Countries-States-Cities-database/master/cities.json",
        "https://raw.githubusercontent.com/lutangar/cities.json/master/cities.json"
    ]
    # Try CSV with country_code
    csv_url = "https://raw.githubusercontent.com/dr5hn/countries-states-cities-database/master/csv/cities.csv"
    # Alternative: worldcities.csv from a better source
    worldcities_csv = "https://raw.githubusercontent.com/plotly/datasets/master/2014_world_gdp_with_codes.csv"
    local_file = "world_cities.json"
    local_csv = "world_cities.csv"
    
    # Try CSV first as it's more reliable
    if os.path.exists(local_csv):
        print(f"Found existing {local_csv}, loading...")
        result = load_cities_from_csv(local_csv)
        if result:
            print(f"Successfully loaded {sum(len(c) for c in result.values())} cities from CSV")
            return result
    
    # Check if JSON file exists and try to load it first
    if os.path.exists(local_file):
        print(f"Found existing {local_file}, attempting to load...")
        try:
            with open(local_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            # Check if it's the nested structure
            if isinstance(data, dict) and 'cities' in data:
                print("Detected nested JSON structure, loading with mapping...")
                result = load_cities_with_mapping(local_file)
                if result:
                    return result
            
            # Try normal parsing
            if isinstance(data, list) or (isinstance(data, dict) and 'cities' not in data):
                cities_data = data if isinstance(data, list) else [data]
                cities_by_country = {}
                for city in cities_data:
                    country_code = None
                    if 'country_code' in city:
                        country_code = city.get('country_code', '').upper()
                    elif 'country' in city:
                        country_code = city.get('country', '').upper()
                    elif 'iso2' in city:
                        country_code = city.get('iso2', '').upper()
                    
                    if country_code and len(country_code) == 2:
                        if country_code not in cities_by_country:
                            cities_by_country[country_code] = []
                        
                        city_name = city.get('name', '')
                        native_name = city.get('name_local', city.get('nativeName', city_name))
                        state = city.get('state_name', city.get('state', city.get('admin_name', '')))
                        
                        try:
                            lat = city.get('latitude', city.get('lat', None))
                            lon = city.get('longitude', city.get('lng', city.get('lon', None)))
                            lat = float(lat) if lat is not None and lat != '' else None
                            lon = float(lon) if lon is not None and lon != '' else None
                        except:
                            lat = None
                            lon = None
                        
                        cities_by_country[country_code].append({
                            "name": city_name,
                            "nativeName": native_name,
                            "state": state,
                            "latitude": lat,
                            "longitude": lon
                        })
                
                if cities_by_country:
                    print(f"Successfully loaded {sum(len(c) for c in cities_by_country.values())} cities from existing file")
                    return cities_by_country
        except Exception as e:
            print(f"Error loading existing file: {e}")
    
    # Try to download CSV first (more reliable)
    if not os.path.exists(local_csv):
        print("Downloading cities CSV dataset...")
        try:
            response = requests.get(csv_url, timeout=60)
            response.raise_for_status()
            with open(local_csv, 'w', encoding='utf-8') as f:
                f.write(response.text)
            print("CSV dataset downloaded successfully!")
            result = load_cities_from_csv(local_csv)
            if result:
                return result
        except Exception as e:
            print(f"CSV download failed: {e}")
    
    # If CSV doesn't work, try JSON
    if not os.path.exists(local_file):
        print("Downloading cities JSON dataset...")
        downloaded = False
        for url in dataset_urls:
            try:
                print(f"Trying: {url}")
                response = requests.get(url, timeout=30)
                response.raise_for_status()
                with open(local_file, 'w', encoding='utf-8') as f:
                    f.write(response.text)
                print("JSON dataset downloaded successfully!")
                downloaded = True
                break
            except Exception as e:
                print(f"Failed: {e}")
                continue
        
        # If JSON download failed, try to use existing file with mapping
        if not downloaded and os.path.exists(local_file):
            print("Using existing JSON file with mapping...")
            result = load_cities_with_mapping(local_file)
            if result:
                return result
        elif not downloaded:
            print("Please download cities data manually or check the file format.")
            return {}
    
    try:
        with open(local_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # Handle different JSON structures
        if isinstance(data, dict):
            if 'cities' in data:
                # Nested structure with 'cities' key
                cities_data = data['cities']
                # This structure needs states and countries mapping
                # Try to load additional mapping files
                return load_cities_with_mapping(local_file)
            else:
                cities_data = data
        else:
            cities_data = data
        
        # Group cities by country code
        cities_by_country = {}
        for city in cities_data:
            # Handle different data formats
            country_code = None
            if 'country_code' in city:
                country_code = city.get('country_code', '').upper()
            elif 'country' in city:
                country_code = city.get('country', '').upper()
            elif 'iso2' in city:
                country_code = city.get('iso2', '').upper()
            
            if country_code and len(country_code) == 2:
                if country_code not in cities_by_country:
                    cities_by_country[country_code] = []
                
                city_name = city.get('name', '')
                native_name = city.get('name_local', city.get('nativeName', city_name))
                state = city.get('state_name', city.get('state', city.get('admin_name', '')))
                
                try:
                    lat = city.get('latitude', city.get('lat', None))
                    lon = city.get('longitude', city.get('lng', city.get('lon', None)))
                    lat = float(lat) if lat is not None and lat != '' else None
                    lon = float(lon) if lon is not None and lon != '' else None
                except:
                    lat = None
                    lon = None
                
                cities_by_country[country_code].append({
                    "name": city_name,
                    "nativeName": native_name,
                    "state": state,
                    "latitude": lat,
                    "longitude": lon
                })
        return cities_by_country
    except Exception as e:
        print(f"Error loading cities dataset: {e}")
        # Try CSV if JSON failed
        if os.path.exists(local_csv):
            print("Trying to load from CSV...")
            return load_cities_from_csv(local_csv)
        import traceback
        traceback.print_exc()
        return {}

def generate_countries_file():
    """Generate countries.json with iso3, iso2, name, native"""
    local_file = "countries_states_cities_full.json"
    
    if not os.path.exists(local_file):
        print(f"File {local_file} not found!")
        return
    
    try:
        print("Generating countries.json...")
        with open(local_file, 'r', encoding='utf-8') as f:
            countries_data = json.load(f)
        
        countries_list = []
        for country in countries_data:
            countries_list.append({
                "iso3": country.get('iso3', ''),
                "iso2": country.get('iso2', '').upper(),
                "name": country.get('name', ''),
                "native": country.get('native', '')
            })
        
        # Sort by iso2
        countries_list.sort(key=lambda x: x['iso2'])
        
        with open('countries.json', 'w', encoding='utf-8') as f:
            json.dump(countries_list, f, ensure_ascii=False, indent=2)
        
        print(f"Created countries.json with {len(countries_list)} countries")
        return countries_list
    except Exception as e:
        print(f"Error generating countries.json: {e}")
        import traceback
        traceback.print_exc()
        return []

def generate_city_files():
    """Generate {cca2}.json files - only list of states (no country info)"""
    data_by_country = load_world_cities_dataset()
    
    if not data_by_country:
        print("No data available.")
        return
    
    print(f"Processing {len(data_by_country)} countries...")
    
    for iso2, country_data in data_by_country.items():
        country_name = country_data["country"]["name"]
        states = country_data["states"]
        
        # Create output file - only states list, no country info
        output_file = f"{iso2}.json"
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(states, f, ensure_ascii=False, indent=2)
        
        print(f"Created {output_file} with {len(states)} states for {country_name}")
    
    print(f"\nCompleted! Generated {len(data_by_country)} state files.")

if __name__ == "__main__":
    # First generate countries.json
    generate_countries_file()
    # Then generate state files
    generate_city_files()

