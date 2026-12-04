# Simulación de tráfico en una ciudad
Se creará un bloque de una ciudad con edificios y señalamientos de tráfico 
para simular el movimiento automovilístico donde los coches siguen las leyes
de tráfico para llegar a su destino

## Cómo funciona
 
El proyecto tiene dos partes que se comunican por HTTP:
 
- **Backend** Carga el mapa de la ciudad, crea los coches, los semáforos y los edificios, y avanza un paso cada vez que el frontend se lo pide.
- **Frontend** Dibuja la ciudad en 3D con lo que le manda el backend.

## Cómo iniciar todo con Docker
 
1. Clona el repositorio y entra a la carpeta donde está el archivo `docker-compose.yml`:
 
```
git clone <url-del-repositorio>
cd <carpeta-del-repositorio>
```
 
2. Construye y levanta el backend y el frontend con un solo comando:
 
```
docker compose up --build
```
 
   La primera vez tarda unos minutos porque descarga e instala las dependencias. Las siguientes veces basta con `docker compose up`.
 
3. Cuando en la terminal aparezca que el servidor de Vite está listo, abre en el navegador:
 
```
http://localhost:5173
```
 
   El backend responde en `http://localhost:8585`.
 
4. Para detener todo, presiona `Ctrl + C` en la terminal, y para borrar los contenedores:
 
```
docker compose down
```
 
### Integrantes del Equipo
Alonso Arechiga

Luis Jaime Arias
