import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
st.set_page_config(page_title='Business Size Analysis',layout='wide')
Y,A,I,S,V,N,Q='Year','Area','Industry','Size band','Variable','Data values_sort','Data Quality Status'
E,J,T='Enterprise count','Employment','Turnover (£m)'; metrics=[E,J,T]
URL='https://raw.githubusercontent.com/satya-siva/Size_Analysis_Of_Business/main/size_analysi_of_business_cleaned.csv'
@st.cache_data(ttl=3600)
def load(source): return pd.read_csv(source,low_memory=False)
with st.sidebar:
    source=st.radio('Dataset source',['GitHub','Upload cleaned CSV'])
    file=URL if source=='GitHub' else st.file_uploader('Cleaned CSV',type='csv')
if file is None: st.stop()
try:
    d=load(file); d[Y]=pd.to_numeric(d[Y],errors='raise').astype(int); d[N]=pd.to_numeric(d[N],errors='coerce')
    required={Y,A,I,S,V,N,Q,'Data description','Year Period','Geographical Level','Business Size Group'}
    if not required.issubset(d): raise ValueError(f'Missing columns: {required-set(d)}')
    if d.duplicated([Y,A,I,S,V,'Data description']).any(): raise ValueError('Duplicate observation keys detected.')
except Exception as exc: st.error(f'Cannot load dataset: {exc}. Try uploading the cleaned CSV.'); st.stop()
industries=d.loc[d[I]!='All industries',I].unique().tolist(); bands=d.loc[d[S]!='All size bands',S].unique().tolist()
with st.sidebar:
    st.header('Dashboard filters'); description='Number'; ys=sorted(d[Y].unique()); mode=st.radio('Year selection',['Single year','Year range','Year period'],index=1)
    if mode=='Single year': years=[st.selectbox('Year',ys,index=len(ys)-1)]
    elif mode=='Year period':
        period=st.selectbox('Year Period',d.sort_values(Y)['Year Period'].unique()); years=sorted(d.loc[d['Year Period']==period,Y].unique())
    else:
        lo,hi=st.select_slider('Year range',ys,value=(ys[0],ys[-1])); years=[y for y in ys if lo<=y<=hi]
    level=st.selectbox('Geographical level',['National','Regional','Local Authority']); options=d.loc[d['Geographical Level']==level,A].unique().tolist()
    if level=='Regional': options=[a for a in options if a!='Mid and South West Wales']
    areas=st.multiselect('Areas',options,default=options,key='areas_'+level)
    inds=st.multiselect('Industries',industries,default=industries); sizes=st.multiselect('Business sizes',bands,default=bands)
if not areas or not inds or not sizes: st.warning('Select at least one area, industry and size.'); st.stop()
percentage=False
latest=max(years); all_i=set(inds)==set(industries); all_s=set(sizes)==set(bands)
base=d[d[Y].isin(years)&d[A].isin(areas)].copy(); audit=base[base[I].isin(inds+(['All industries'] if all_i else []))&base[S].isin(sizes+(['All size bands'] if all_s else []))].copy()
audit=audit[audit['Data description'].eq(description)].copy()
num=d[d['Data description'].eq(description)].copy(); num.loc[num[Q].isin(['Restricted','Unavailable']),N]=np.nan
def aggregate(num,years,areas,inds,sizes,groups):
    groups=list(groups); aa=areas if A in groups or not {'United Kingdom','Wales'}.issubset(areas) else ['United Kingdom']; ii=inds if I in groups or set(inds)!=set(industries) else ['All industries']; ss=sizes if S in groups or set(sizes)!=set(bands) else ['All size bands']
    idx=pd.MultiIndex.from_product([years,aa,ii,ss,metrics],names=[Y,A,I,S,V]); z=num.set_index([Y,A,I,S,V])[N].reindex(idx).reset_index(); keys=[Y]+groups+[V]
    g=z.groupby(keys,sort=True)[N]; out=g.agg(['sum','count','size']).reset_index(); out['value']=out['sum'].where(out['count']>0); out['coverage']=out['count']/out['size']; result=out.pivot(index=[Y]+groups,columns=V,values='value').reset_index(); cov=out.pivot(index=[Y]+groups,columns=V,values='coverage').reset_index(); return result,cov
# Partial sums are explicitly labelled; no fabricated values or zero substitution.
def cube(*groups): return aggregate(num,years,areas,inds,sizes,groups)[0]
period_label=str(years[0]) if len(years)==1 else f'{years[0]}–{years[-1]} (annual average)'
def snap(*groups):
    x=cube(*groups)
    return x.groupby(list(groups),as_index=False)[metrics].mean() if groups else pd.DataFrame([x[metrics].mean()])
def scoped(*groups, yy=None, aa=None, ii=None, ss=None, average=True):
    x,c=aggregate(num,years if yy is None else yy,areas if aa is None else aa,inds if ii is None else ii,sizes if ss is None else ss,groups)
    return x.groupby(list(groups),as_index=False)[metrics].mean() if average and groups else x
local_authorities=d.loc[d['Geographical Level'].eq('Local Authority'),A].unique().tolist()
welsh_regions=[a for a in d.loc[d['Geographical Level'].eq('Regional'),A].unique() if a!='Mid and South West Wales']
def fmt(v): return 'Not available' if pd.isna(v) or not np.isfinite(v) else f'{v:,.2f}'.rstrip('0').rstrip('.')
def pct(v): return 'Not available' if pd.isna(v) else fmt(v)+'%'
def table(x): st.dataframe(x.astype(object).where(x.notna(),'Not available'),hide_index=True,use_container_width=True)
def chart(f):
    # Every chart has a descriptive title, units, legend and visible data labels where appropriate.
    f.update_layout(title_x=0.02, title_font_size=20, margin=dict(t=85,b=65), legend_title_text=f.layout.legend.title.text or 'Series')
    for tr in f.data:
        if tr.type=='bar':
            vals=tr.x if tr.orientation=='h' else tr.y
            tr.update(text=[fmt(v) if pd.notna(v) else '' for v in vals],textposition='auto',cliponaxis=False)
        elif tr.type=='pie':
            tr.update(textinfo='label+percent',hovertemplate='%{label}: %{value:,.2f} (%{percent})<extra></extra>')
        elif tr.type=='scatter' and 'lines' in (tr.mode or ''):
            tr.update(mode='lines+markers+text',text=[fmt(v) if pd.notna(v) else '' for v in tr.y],textposition='top center',cliponaxis=False)
    if f.layout.xaxis.title.text=='Year': f.update_xaxes(dtick=1)
    if f.layout.yaxis.title.text in ('Share (%)','Year-on-year growth (%)'): f.update_yaxes(ticksuffix='%')
    st.plotly_chart(f,use_container_width=True)
    notes=[]
    for tr in f.data:
        kind=tr.type
        if kind=='heatmap':
            z=np.asarray(tr.z,dtype=float); mask=np.isfinite(z)
            if mask.any():
                notes.append(f'Heatmap values range from {fmt(z[mask].min())} to {fmt(z[mask].max())}. Darker or lighter cells follow the displayed colour scale.')
                if z.ndim==2 and tr.x is not None and tr.y is not None:
                    r,c=np.unravel_index(np.nanargmax(z),z.shape); notes.append(f'Highest cell: {tr.y[r]} / {tr.x[c]}.')
            continue
        if kind in ('pie','treemap'):
            vals=pd.to_numeric(pd.Series(tr.values),errors='coerce'); labels=list(tr.labels)
            if vals.notna().any() and vals.sum()>0:
                k=vals.idxmax(); notes.append(f'{labels[k]} is the largest displayed contribution: {fmt(vals[k])} ({pct(vals[k]/vals.sum()*100)} of displayed values).')
            continue
        if kind=='histogram':
            v=pd.Series(tr.x).value_counts();
            if not v.empty: notes.append(f'{tr.name or "Records"}: {int(v.sum())} records; highest frequency at {v.idxmax()} ({v.max()} records).')
            continue
        horizontal=getattr(tr,'orientation',None)=='h'; raw=tr.x if horizontal else tr.y; labels=tr.y if horizontal else tr.x
        if raw is None: continue
        v=pd.to_numeric(pd.Series(raw),errors='coerce'); valid=v.dropna(); name=tr.name or 'Displayed series'
        if valid.empty: continue
        if kind=='box': notes.append(f'{name}: median {fmt(valid.median())}, middle 50% from {fmt(valid.quantile(.25))} to {fmt(valid.quantile(.75))}.'); continue
        if kind=='scatter' and 'lines' not in (tr.mode or ''):
            xx=pd.to_numeric(pd.Series(tr.x),errors='coerce'); r=xx.corr(v) if len(valid)>1 else np.nan; notes.append(f'{name}: {len(valid)} plotted observations; Pearson r = {fmt(r)}. Association does not establish causation.'); continue
        hi,lo=valid.idxmax(),valid.idxmin(); lab=lambda k: str(labels[k]) if labels is not None else str(k)
        notes.append(f'{name}: highest {fmt(valid[hi])} at {lab(hi)}; lowest {fmt(valid[lo])} at {lab(lo)}.')
        if kind=='scatter' and len(valid)>1:
            a,b=v.iloc[0],v.iloc[-1]; notes.append(f'First to last displayed point: {fmt(a)} to {fmt(b)} ({pct((b/a-1)*100) if pd.notna(a) and a>0 and pd.notna(b) else "percentage change unavailable"}).')
    st.markdown('**Results and observations — current filters**')
    st.write(' '.join(notes) if notes else 'No usable values for this visualisation under the current filters.')

def answer(q,a): st.markdown('**'+q+'**'); st.write(a)
def change(x,m):
    if len(x)<2: return np.nan
    x=x.sort_values(Y); a,b=x[m].iloc[[0,-1]]; return (b/a-1)*100 if len(x)>1 and pd.notna(a) and a>0 and pd.notna(b) else np.nan
def delta(x,m): return f'{min(years)}–{latest}: {pct(change(x,m))}' if len(years)>1 else 'Select multiple years to calculate change.'
def ranking(x,g,m):
    z=x.dropna(subset=[m]); return 'No usable observations in this selection.' if z.empty else f'{z.loc[z[m].idxmax(),g]} — {pct(z[m].max()) if percentage and m in metrics else fmt(z[m].max())} ({int(z.loc[z[m].idxmax(),Y]) if Y in z else period_label}).'
def rank(q,g,m): answer(q,ranking(snap(g),g,m))
def growth(g,m): return pd.DataFrame([{g:k,'Change (%)':change(x,m)} for k,x in cube(g).groupby(g)]).sort_values('Change (%)',ascending=False)
def share(x,m,group=None):
    x=x.copy(); den=x.groupby(group)[m].transform('sum') if group else x[m].sum(min_count=1); x['Share (%)']=x[m]/np.where(den>0,den,np.nan)*100; return x
def bar(x,g,m): chart(px.bar(x.sort_values(m),x=m,y=g,orientation='h',title=f'{m} by {g} — {period_label}',labels={g:g,m:m}))
def line(x,m,g=None): chart(px.line(x,x=Y,y=m,color=g,markers=True,title=f'{m} over time'+(f' by {g}' if g else '')+f' — {min(years)}–{latest}',labels={Y:'Year',m:m,**({g:g} if g else {})}))
def yoy(x,m):
    x=x.sort_values(Y); return (x[m].pct_change(fill_method=None)*100).where(x[Y].diff()==1).replace([np.inf,-np.inf],np.nan)
def ratio(x,a,b):
    if percentage: return pd.Series(np.nan,index=x.index)
    return x[a]/x[b].where(x[b]>0)
trend,cov=aggregate(num,years,areas,inds,sizes,()); last=trend[metrics].mean(); coverage=cov.iloc[-1]
st.title('Business Size Analysis')
st.caption(f'{min(years)}–{latest} | {level} | {", ".join(areas)} | Industries: {", ".join(inds)} | Sizes: {", ".join(sizes)}')
header_mode='Annual average' if len(years)>1 else 'Selected year'
st.caption(f'Header KPIs: {header_mode} across {len(years)} selected year(s). Each usable year has equal weight; missing years are excluded and disclosed. Annual counts are not summed across years.')
def header_cards(label, values, coverage):
    st.subheader(label)
    for col,m in zip(st.columns(3),metrics):
        v=values[m].mean(); n=values[m].count()
        title=m.replace(' (£m)','')+' (% of total)' if percentage else m
        col.metric(title,pct(v) if percentage else fmt(v))
        col.caption(f'{n}/{len(years)} usable years · {coverage[m].mean():.0%} usable component cells')
if level=='National':
    area_values,area_cov=aggregate(num,years,areas,inds,sizes,[A])
    for area in areas:
        header_cards(area,area_values[area_values[A]==area],area_cov[area_cov[A]==area])
    if len(areas)>1:
        st.info('UK includes Wales. Header cards show both separately; non-geographical totals and trends below use the UK only to avoid double counting. Geography comparisons show both.')
else:
    header_cards(', '.join(areas) if len(areas)==1 else 'Selected areas combined',trend,cov)
st.caption(f'Overview answers and category comparisons use {period_label}; historical charts use all selected years.')
st.caption('Selected measurement: '+description+'. Restricted/unavailable values are excluded. Incomplete sums represent observed components only, not full totals; comparisons and shares may be biased by differing coverage. UK and Wales are never added together. Turnover is nominal £m.')
if (cov[metrics]<1).any().any() or (level=='National' and (area_cov[metrics]<1).any().any()): st.warning('Some selected totals have incomplete coverage. See Data quality and coverage tables; do not interpret partial totals as complete population estimates.')
if latest==2025: st.caption('2025 includes provisional observations.')
page=st.radio('Analysis section',['Overview','Yearly growth','Industry','Business size','Geography','Employment','Turnover','Relationships','Advanced statistics','Data quality'],horizontal=True)
if page=='Overview':
    for m,q in zip(metrics,['How many businesses are operating across the UK (selected geography)?','What is the total employment associated with these businesses?','What is the total business turnover?']):
        if level=='National':
            result='; '.join(f'{a}: {fmt(area_values.loc[area_values[A]==a,m].mean())}' for a in areas)
        else: result=fmt(last[m])
        answer(q,f'{result} — {header_mode}, {period_label}'+(' (£m)' if m==T else ''))
    answer('How have these three measurements changed over time?', '; '.join(m+': '+delta(trend,m) for m in metrics)); m=st.selectbox('Trend metric',metrics); line(trend,m); table(trend)
    x=scoped(S,ss=bands); st.caption('Smaller versus larger comparison uses all size bands.'); x['Group']=x[S].map(d.drop_duplicates(S).set_index(S)['Business Size Group']); x=x.groupby('Group')[E].sum(min_count=1).reset_index(); answer('What percentage of businesses are smaller versus larger businesses?','Shares of usable selected size observations:'); table(share(x,E)); chart(px.pie(x.dropna(subset=[E]),names='Group',values=E,title=f'Enterprise distribution: smaller versus larger businesses — {period_label}',labels={'Group':'Business size group',E:E}))
elif page=='Yearly growth':
    answer('Which year recorded the highest number of enterprises?',ranking(trend,Y,E)); x=trend.copy()
    for m in metrics: x[m+' growth (%)']=yoy(x,m)
    z=x.dropna(subset=[E+' growth (%)']); answer('Which year experienced the highest business growth?','No valid consecutive years.' if z.empty else f'{z.loc[z[E+" growth (%)"].idxmax(),Y]:.0f}: {pct(z[E+" growth (%)"].max())}')
    for m,q in [(J,'How has employment changed over the years?'),(T,'How has business turnover changed?')]: answer(q,delta(trend,m)); line(trend,m)
    answer('Were there significant changes during 2020–2021?','Descriptive changes only; no causal or statistical significance claim.'); st.caption('Fixed COVID comparison years override the global year selection for this question only.'); covid=scoped(yy=[y for y in [2019,2020,2021] if y in ys],average=False);
    for metric in metrics: covid[metric+' growth (%)']=yoy(covid,metric)
    table(covid[covid[Y].between(2020,2021)])
    answer('What is the annual percentage growth rate?','Consecutive selected years only.'); table(x); m=st.selectbox('Growth chart metric',metrics); chart(px.bar(x,x=Y,y=m+' growth (%)',title=f'Annual growth in {m} — {min(years)}–{latest}',labels={Y:'Year',m+' growth (%)':'Year-on-year growth (%)'})); line(trend,E)
elif page=='Industry':
    for m,q in zip(metrics,['Which industry has the highest number of enterprises?','Which industry contributes the most employment?','Which industry generates the highest turnover?']): rank(q,I,m); bar(snap(I),I,m)
    m=st.selectbox('Industry growth metric',metrics); z=growth(I,m); answer('Which industries experienced the strongest growth?','Positive endpoint changes:'); table(z[z['Change (%)']>0]); answer('Which industries experienced declining business activity?','Negative endpoint changes:'); table(z[z['Change (%)']<0]); line(cube(I),m,I)
    answer('How does business size distribution differ between industries?','Enterprise counts by selected industry and size.'); chart(px.bar(snap(I,S),x=I,y=E,color=S,title=f'Enterprise count by industry and business size — {period_label}',labels={I:'Industry',E:E,S:'Business size band'})); table(snap(I,S))
    st.subheader('Industry performance: advanced visualisations')
    z=snap(I).dropna(subset=[T]); z=z[z[T]>0]
    if not z.empty: chart(px.treemap(z,path=[I],values=T,title=f'Turnover contribution by industry — {period_label}'))
    hm=st.selectbox('Industry heatmap metric',metrics,key='industry_heatmap'); h=cube(I).pivot(index=I,columns=Y,values=hm)
    chart(px.imshow(h,aspect='auto',text_auto='.3s',title=f'{hm} by industry and year',labels={'x':'Year','y':'Industry','color':hm}))
elif page=='Business size':
    x=share(scoped(S,ss=bands),E); st.caption('Micro share uses all size bands, independent of the global size selection.'); answer('What proportion of businesses are micro businesses?', '; '.join(pct(v) for v in x.loc[x[S].str.startswith('Micro'),'Share (%)']) or 'Micro not selected.'); chart(px.pie(x.dropna(subset=[E]),names=S,values=E,hole=.45,title=f'Enterprise distribution by business size — {period_label}',labels={S:'Business size band',E:E})); rank('Which size band employs the most people?',S,J); rank('Which size band contributes the highest turnover?',S,T)
    z=scoped(S,ss=bands,average=False); st.caption('Micro and smaller/larger growth comparisons use all size bands.'); micro=z[z[S].str.startswith('Micro')]; answer('How has the number of micro businesses changed?',delta(micro,E) if not micro.empty else 'Micro not selected.'); line(z,E,S)
    z['Group']=z[S].map(d.drop_duplicates(S).set_index(S)['Business Size Group']); g=z.groupby([Y,'Group'])[E].sum(min_count=1).reset_index(); answer('Are larger businesses growing faster than smaller businesses?','Compare endpoint growth by group:'); table(pd.DataFrame([{'Group':k,'Growth (%)':change(v,E)} for k,v in g.groupby('Group')]))
    z=share(scoped(I,S,ss=bands),E,I); answer('Which industries have the highest concentration of large businesses?','Large enterprise share within selected sizes:'); table(z[z[S].str.startswith('Large')].sort_values('Share (%)',ascending=False)); chart(px.bar(z,x=I,y='Share (%)',color=S,title=f'Enterprise size composition within industries — {period_label}',labels={I:'Industry',S:'Business size band','Share (%)':'Share (%)'}))
    h=share(scoped(I,S,ss=bands),E,I).pivot(index=I,columns=S,values='Share (%)')
    chart(px.imshow(h,aspect='auto',text_auto='.1f',title=f'Business size concentration by industry — {period_label}',labels={'x':'Business size band','y':'Industry','color':'Share (%)'}))
elif page=='Geography':
    st.subheader('Geographical comparison')
    gl=st.selectbox('Comparison geographical level',['National','Regional','Local Authority'],index=['National','Regional','Local Authority'].index(level),key='geo_local_level')
    opts=d.loc[d['Geographical Level'].eq(gl),A].unique().tolist() if gl!='Regional' else welsh_regions
    ga=st.multiselect('Areas for geographical comparison',opts,default=opts,key='geo_local_'+gl)
    st.caption('These controls apply only to the geographical comparison below. Global years, industries and business sizes still apply.')
    if ga:
        gx=scoped(A,aa=ga)
        for m,q in [(E,'Which geographical area has the highest enterprise count?'),(J,'Which area has the highest employment?'),(T,'Which area generates the highest turnover?')]: answer(q,ranking(gx,A,m))
        m=st.selectbox('Geographical comparison metric',metrics); bar(gx,A,m)
        gm=st.selectbox('Area growth metric',metrics,key='area_growth'); gt=scoped(A,aa=ga,average=False)
        answer('Which areas have experienced the highest business growth?','Endpoint changes for the locally selected areas:'); table(pd.DataFrame([{A:k,'Change (%)':change(v,gm)} for k,v in gt.groupby(A)]).sort_values('Change (%)',ascending=False)); line(gt,gm,A)
    else: st.info('Choose at least one comparison area here.')
    st.subheader('Welsh local authority business population')
    la=st.multiselect('Local authorities to rank',local_authorities,default=local_authorities,key='la_rank')
    st.caption('Independent of global geography; defaults to all Welsh local authorities.')
    if la:
        lx=scoped(A,aa=la); answer('Which Welsh local authority has the highest business population?',ranking(lx,A,E)); bar(lx,A,E)
    else: answer('Which Welsh local authority has the highest business population?','Choose local authorities above.')
    st.subheader('Cardiff, Swansea and Newport comparison')
    cities=[a for a in local_authorities if a in ['Cardiff','Swansea','Newport']]
    ca=st.multiselect('Cities to compare',cities,default=cities,key='city_compare'); cm=st.selectbox('City comparison metric',metrics,key='city_metric')
    if ca:
        cx=scoped(A,aa=ca); answer('How do Cardiff, Swansea and Newport compare?',ranking(cx,A,cm)); table(cx); bar(cx,A,cm); line(scoped(A,aa=ca,average=False),cm,A)
    else: answer('How do Cardiff, Swansea and Newport compare?','Choose cities above.')
elif page=='Employment':
    rank('Which industry employs the highest number of people?',I,J); bar(snap(I),I,J); rank('Which business size band provides the most employment?',S,J); bar(snap(S),S,J); answer('How has employment changed between 2010 and 2025 (selected years)?',delta(trend,J)); line(trend,J); rank('Which geographical areas have the highest employment?',A,J); bar(snap(A),A,J); answer('What is the average employment per enterprise?','Select Number to calculate employees per enterprise.' if percentage else fmt(ratio(pd.DataFrame([trend.dropna(subset=[J,E])[[J,E]].mean()]),J,E).iloc[0])+' employees per enterprise (observed totals)'); x=snap(I); x['Employees per enterprise']=ratio(x,J,E); table(x)
elif page=='Turnover':
    for g,q in [(I,'Which industry generates the highest turnover?'),(S,'Which business size band contributes the most turnover?'),(A,'Which geographical area generates the highest turnover?')]: rank(q,g,T); bar(snap(g),g,T)
    answer('How has turnover changed over the years?',delta(trend,T)); line(trend,T); x=snap(I); m='Turnover per enterprise (£)'; x[m]=ratio(x,T,E)*1e6; answer('Which industry has the highest average turnover per enterprise?',ranking(x,I,m)); table(x); bar(x,I,m)
elif page=='Relationships':
    st.caption('Micro dominance and large-business shares compare all size bands, regardless of the global size selection.'); x=share(scoped(I,S,ss=bands),E,I); winners=x.dropna(subset=[E]).sort_values(E,ascending=False).drop_duplicates(I); answer('Are micro businesses dominant across all industries?',f'Micro leads in {winners[S].str.startswith("Micro").sum()} of {len(winners)} industries with usable observations.'); table(winners[[I,S,E]]); answer('Which industries have a greater proportion of large businesses?','Ranked shares:'); table(x[x[S].str.startswith('Large')].sort_values('Share (%)',ascending=False)); chart(px.bar(x,x=I,y='Share (%)',color=S,title=f'Enterprise size composition within industries — {period_label}',labels={I:'Industry',S:'Business size band','Share (%)':'Share (%)'}))
    z=snap(I).dropna(subset=[E,T]); r=z[E].corr(z[T]) if len(z)>1 else np.nan; answer('Do industries with more enterprises necessarily generate higher turnover?',f'Not necessarily. Pearson r = {fmt(r)} across {len(z)} selected industries.'); chart(px.scatter(z,x=E,y=T,hover_name=I,title=f'Enterprise count versus turnover by industry — {period_label}',labels={E:E,T:T})); rank('Which business size bands contribute most to employment?',S,J); table(share(snap(S),J)); answer('How does the distribution of business sizes vary by geographical area?','Observed enterprise shares within each area:'); z=share(snap(A,S),E,A); chart(px.bar(z,x=A,y='Share (%)',color=S,title=f'Enterprise size composition by area — {period_label}',labels={A:'Geographical area',S:'Business size band','Share (%)':'Share (%)'})); table(z)
    b=snap(I).dropna(subset=metrics); b=b[b[J]>0]
    if not b.empty: chart(px.scatter(b,x=E,y=T,size=J,color=I,hover_name=I,size_max=55,title=f'Business population, employment and turnover — {period_label}',labels={E:E,T:T,J:'Employment (bubble size)',I:'Industry'}))
elif page=='Advanced statistics':
    st.header('Advanced statistical analysis'); m=st.selectbox('Ranking and distribution metric',metrics,key='stats_metric'); g=st.selectbox('Ranking and distribution dimension',[I,A,S],key='stats_dim'); x=cube(g); z=snap(g); st.subheader('Ranking and percentage contribution'); table(share(z,m).sort_values(m,ascending=False)); bar(z,g,m); st.subheader('Descriptive statistics'); table(x[metrics].describe().reset_index()); st.subheader('Trend and year-on-year growth'); m=st.selectbox('Trend metric',metrics,key='advanced_trend'); g=st.selectbox('Trend dimension',[I,A,S],key='advanced_dim'); x=cube(g); line(x,m,g); x['Growth (%)']=x.groupby(g)[m].pct_change(fill_method=None)*100; x.loc[x.groupby(g)[Y].diff()!=1,'Growth (%)']=np.nan; x['Growth (%)']=x['Growth (%)'].replace([np.inf,-np.inf],np.nan); table(x)
    st.subheader('Correlation'); matched=cube(A,I,S).dropna(subset=metrics); matched=matched[matched[A]!='Wales'] if {'United Kingdom','Wales'}.issubset(areas) else matched; st.caption(f'{len(matched)} matched observations; descriptive association only.');
    if len(matched)>1: chart(px.imshow(matched[metrics].corr(),zmin=-1,zmax=1,text_auto='.2f',title='Pearson correlation between business measures',labels={'x':'Business measure','y':'Business measure','color':'Pearson r'})); chart(px.scatter(matched,x=E,y=T,color=I,hover_data=[A,S,Y],title='Enterprise count versus turnover across matched observations',labels={E:E,T:T,I:'Industry'}))
    else: st.info('At least two matched observations are needed.')
    st.subheader('Outlier analysis (IQR)'); valid=x[m].dropna(); q1,q3=valid.quantile([.25,.75]); spread=q3-q1; out=x[(x[m]<q1-1.5*spread)|(x[m]>q3+1.5*spread)]; st.write(f'{len(out)} potential outliers among {len(valid)} usable observations. These are not automatically errors.'); chart(px.box(x,x=g,y=m,title=f'Distribution and potential outliers: {m} by {g}',labels={g:g,m:m})); table(out)
    st.subheader('Distribution of annual observations')
    hm=st.selectbox('Distribution metric',metrics,key='hist_metric'); hd=st.selectbox('Distribution dimension',[I,A,S],key='hist_dim'); hx=cube(hd).dropna(subset=[hm])
    if not hx.empty:
        counts,edges=np.histogram(hx[hm],bins=min(12,max(1,int(np.sqrt(len(hx)))))); hist=pd.DataFrame({'Interval':[f'{a:,.2f}–{b:,.2f}' for a,b in zip(edges[:-1],edges[1:])],'Frequency':counts})
        chart(px.bar(hist,x='Interval',y='Frequency',title=f'Histogram of annual {hm} by {hd} — {min(years)}–{latest}',labels={'Interval':hm+' interval','Frequency':'Observation count'}))
else:
    st.header('Data quality assessment'); st.write(f'{len(audit):,} selected source records; {audit[N].isna().sum():,} missing cleaned values; {audit.duplicated().sum():,} exact duplicates.'); counts=audit[Q].value_counts().rename_axis(Q).reset_index(name='Records'); table(counts); chart(px.bar(counts,x=Q,y='Records',title='Selected records by data quality status',labels={Q:'Data quality status','Records':'Record count'})); chart(px.bar(audit.groupby([Y,Q]).size().reset_index(name='Records'),x=Y,y='Records',color=Q,title='Annual record counts by data quality status',labels={Y:'Year',Q:'Data quality status','Records':'Record count'})); st.subheader('Annual usable component coverage'); table(cov); st.caption('Original missingness cannot be independently verified using the cleaned CSV alone.')
with st.expander('Eight main research questions — consolidated findings'):
    answer('How has the number of businesses in the UK changed between 2010 and 2025?',delta(trend,E))
    answer('Which industries contribute the most to the UK business population?',ranking(snap(I),I,E))
    answer('How is the UK business population distributed across different business size bands?', 'Shares within the current selection:'); table(share(snap(S),E))
    st.caption('Welsh business activity question uses all Welsh local authorities, independent of global geography.'); answer('Which geographical areas in Wales have the highest business activity?', '; '.join(m+': '+ranking(scoped(A,aa=local_authorities),A,m) for m in metrics))
    answer('How does employment vary across industries and business size categories?', 'Selected industry and size combinations:'); table(snap(I,S)[[I,S,J]])
    answer('Which business size categories contribute the most to total turnover?',ranking(snap(S),S,T))
    answer('How have employment and turnover changed over the study period?',delta(trend,J)+'; '+delta(trend,T))
    z=snap(I).dropna(subset=metrics); answer('What relationships exist between business population, employment and turnover?',f'Pearson correlations across {len(z)} matched selected industries:'); table(z[metrics].corr().reset_index())
with st.expander('Coverage and filtered source data'):
    table(cov); st.download_button('Download annual totals',trend.to_csv(index=False),'annual_totals.csv'); st.download_button('Download coverage',cov.to_csv(index=False),'coverage.csv'); st.download_button('Download selected source records',audit.to_csv(index=False),'filtered.csv'); st.caption('Source records for the selected measurement type.'); table(audit[[Y,A,I,S,V,N,Q]].head(500))
