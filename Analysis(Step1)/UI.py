import streamlit as st
import pandas as pd
import json

st.set_page_config(page_title="Ahmedabad Cafe Finder", layout="wide")
st.title("☕ Ahmedabad Cafe Recommendation Engine")

# Load your cleaned data
@st.cache_data
def load_data():
    df = pd.read_csv('cafes_ahmedabad_cleaned.csv')
    
    # Quick Rule-Based Mood Tagging (Basic Example)
    def assign_vibe(row):
        types = str(row.get('Types', '')).lower()
        summary = str(row.get('Editorial Summary', '')).lower()
        name = str(row.get('Display Name', '')).lower()
        
        if 'roastery' in name or 'artisan' in summary or 'specialty' in summary:
            return 'Aesthetic Roastery'
        elif row.get('Outdoor Seating') == True or 'rooftop' in summary:
            return 'Cozy / Date Night'
        elif row.get('Good for Groups') == True or 'game' in types:
            return 'Lively Hangout'
        else:
            return 'Casual Dining'

    df['Vibe'] = df.apply(assign_vibe, axis=1)
    return df

df = load_data()

# Sidebar Filters
st.sidebar.header("Find your vibe")
selected_area = st.sidebar.selectbox("Choose Area", ["All"] + sorted(df['Source Search Area'].dropna().unique().tolist()))
selected_vibe = st.sidebar.selectbox("Choose Vibe/Mood", ["All"] + sorted(df['Vibe'].unique().tolist()))

# Filter Dataframe
filtered_df = df.copy()
if selected_area != "All":
    filtered_df = filtered_df[filtered_df['Source Search Area'] == selected_area]
if selected_vibe != "All":
    filtered_df = filtered_df[filtered_df['Vibe'] == selected_vibe]

# Sort by Best Rated
filtered_df = filtered_df.sort_values(by=['Rating', 'User Rating Count'], ascending=[False, False])

# Display Results
st.write(f"Showing {len(filtered_df)} cafes matching your criteria:")

for idx, row in filtered_df.head(20).iterrows():
    with st.container():
        st.subheader(f"✨ {row['Display Name']}")
        col1, col2 = st.columns([2, 1])
        with col1:
            st.caption(f"📍 {row['Formatted Address']} | **Area:** {row['Source Search Area']}")
            if pd.notna(row['Editorial Summary']):
                st.write(f"*{row['Editorial Summary']}*")
            st.write(f"🏷️ **Assigned Vibe:** {row['Vibe']}")
        with col2:
            st.metric(label="Rating", value=f"⭐ {row['Rating']}", delta=f"{int(row['User Rating Count'])} reviews")
            if pd.notna(row['Google Maps URI']):
                st.markdown(f"[🗺️ Open in Maps]({row['Google Maps URI']})")
        st.markdown("---")