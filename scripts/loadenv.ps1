# Define the path to your .env file
$envFilePath = "D:\Desktop\Stage\tsetmc\.env.dev"

# Read the .env file and process each line
Get-Content $envFilePath | ForEach-Object {
    # Skip empty lines and comments
    if (![string]::IsNullOrWhiteSpace($_) -and -not $_.Trim().StartsWith("#")) {
        # Split the line into key-value pair
        $key, $value = $_.Split("=", 2)

        # Trim whitespace and remove quotes if present
        $key = $key.Trim()
        $value = $value.Trim().Trim('"')

        # Set the environment variable
        [Environment]::SetEnvironmentVariable($key, $value, "Process")
    }
}

# Verify the environment variables
Get-ChildItem Env: